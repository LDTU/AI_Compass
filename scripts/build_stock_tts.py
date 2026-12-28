"""Dựng audio tĩnh cho câu soạn sẵn, bài toán neo, câu hỏi của Bơ, câu Bơ nói sai và Thẻ Sự Thật.

    uv run python ../scripts/build_stock_tts.py --dry-run     # đếm câu, ký tự
    uv run python ../scripts/build_stock_tts.py --provider local --bo-voice-url http://127.0.0.1:8001

Lệnh thứ hai cần dịch vụ voice/ đang chạy; nó bỏ qua file chưa đổi và xóa file không còn dùng. Mỗi câu của Bơ được chính
phần nghe của app nghe lại, vì model giọng này đôi khi đọc sót chữ: chưa khớp thì đọc lại, giữ lần khớp nhất.

Đường dẫn phải khớp app/engine/stock_lines.py. `manifest.json` ghi hash của giọng và lời thoại để chỉ dựng lại câu đã
sửa. Sửa content/ hay app/voice/ mà quên chạy lại thì tests/test_stock_audio.py báo.
"""

from __future__ import annotations

from _common import ROOT  # thêm repo vào sys.path nên phải đứng trước

# isort: split
import argparse
import asyncio
import hashlib
import json
import os
import re
from difflib import SequenceMatcher
from pathlib import Path

from content.schema import load_all, load_stock

from app.engine.stock_lines import card_audio_ref, ku_audio_ref, ladder_audio_ref, misconception_audio_ref
from app.voice import VoiceError, VoiceProvider, make_voice
from app.voice.spoken import spoken
from fetch_voice_models import DEFAULT_DIR

PUBLIC = ROOT / "web" / "public"
BO, NARRATOR = "bo_v2", "narrator_v1"
TRIES, CLEAR, UNCLEAR = 4, 0.95, 0.75


def lines() -> list[tuple[str, str, str]]:
    """(đường dẫn công khai, giọng, lời thoại)"""
    bundles = load_all()
    out = [(f"/audio/stock/{BO}/{s.id}.mp3", BO, s.text) for s in load_stock().lines]
    for c in (c for b in bundles for c in b.topic.concepts):
        out.append((f"/audio/anchor/{BO}/{c.concept_id}.mp3", BO, c.warmup.prompt))
        out += [(ku_audio_ref(k.ku_id), BO, k.naive_prompt) for k in c.knowledge_units]
    out += [
        (misconception_audio_ref(m.misconception_id), BO, m.statement)
        for b in bundles
        for m in b.misconceptions
        if m.type == "fake_fact"
    ]
    wrongs = [m for b in bundles for m in b.misconceptions if m.ladder]
    out += [(ladder_audio_ref(m.misconception_id), BO, m.ladder.counterexample) for m in wrongs]
    for c in (c for b in bundles for c in b.cards):
        trap = f" Nhớ nha: {c.common_trap}" if c.common_trap else ""  # như vi.card.trap trên màn
        out.append((card_audio_ref(c.knowledge_card_id), NARRATOR, f"{c.rule_text} {c.example_text}{trap}"))
    return out


def digest(voice_key: str, text: str) -> str:
    return hashlib.sha256(f"{voice_key}|{text}".encode()).hexdigest()


def save(path: Path, manifest: dict[str, str]) -> None:
    path.write_text(json.dumps(dict(sorted(manifest.items())), indent=1) + "\n")


def _words(text: str) -> list[str]:
    return re.sub(r"[^\w\s]", " ", text.lower()).split()


async def _heard(voice: VoiceProvider, audio: bytes, text: str) -> float:
    """Phần lời nghe lại được, 0 tới 1. Phần nghe dừng ở 16 giây nên câu dài hơn chỉ so phần đầu."""
    result = await voice.transcribe(audio, "audio/mpeg", 0)
    want, got = _words(spoken(text)), _words(result.text)
    if result.audio_ms >= 15_900:
        want = want[: len(got)]
    return SequenceMatcher(None, want, got, autojunk=False).ratio()


async def speak(voice: VoiceProvider, text: str, voice_id: str) -> tuple[float, bytes]:
    best = (-1.0, b"")
    for _ in range(TRIES if voice_id == BO else 1):
        audio = b"".join([chunk async for chunk in voice.synthesize_stream(text, voice_id)])
        if not audio or voice_id != BO:
            return 1.0, audio
        best = max(best, (await _heard(voice, audio, text), audio))
        if best[0] >= CLEAR:
            break
    return best


async def main(args: argparse.Namespace) -> None:
    wanted = lines()
    print(f"{len(wanted)} câu, {sum(len(t) for _, _, t in wanted):,} ký tự")
    if args.dry_run:
        return
    voice = make_voice(args.provider, DEFAULT_DIR, args.bo_voice_url)
    if args.provider == "local":
        voice.speaker.spare = False  # tiếng tĩnh dùng lâu dài: không được lẫn giọng dự phòng
    manifest_path = PUBLIC / "audio" / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    for ref in manifest.keys() - {ref for ref, _, _ in wanted}:
        (PUBLIC / ref.lstrip("/")).unlink(missing_ok=True)
        del manifest[ref]
    built, failed, unclear = 0, [], []
    for ref, voice_id, text in wanted:
        key = digest(voice.voice_key(voice_id), text)
        path = PUBLIC / ref.lstrip("/")
        if manifest.get(ref) == key and path.exists():
            continue
        try:
            score, audio = await speak(voice, text, voice_id)
        except VoiceError as exc:
            failed.append(f"{ref} ({exc}): {text}")
            continue
        if not audio:
            raise SystemExit(f"Nhà cung cấp {voice.name!r} không trả âm thanh (giọng giả lập thì không dựng được)")
        if score < UNCLEAR:
            unclear.append(f"{score:.2f} {ref}: {text}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(audio)
        manifest[ref] = key
        built += 1
        save(manifest_path, manifest)  # sau mỗi file: đứt giữa chừng thì lần sau không phải dựng lại từ đầu
    save(manifest_path, manifest)
    print(f"Đã dựng {built} file")
    if unclear:
        print("Nên nghe lại, phần nghe của app chưa nhận đủ lời:\n" + "\n".join(sorted(unclear)))
    if failed:
        why = "voice_service: dịch vụ voice/ chưa chạy hoặc quá tải; unknown_word: sửa câu trong content/ hoặc spoken.py"
        raise SystemExit(f"Chưa đọc được ({why}):\n" + "\n".join(failed))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--provider", default=os.environ.get("VOICE_PROVIDER", "mock"))
    parser.add_argument("--bo-voice-url", default=os.environ.get("BO_VOICE_URL", ""))
    asyncio.run(main(parser.parse_args()))
