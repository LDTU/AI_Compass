"""Dựng audio tĩnh cho câu soạn sẵn, bài toán neo, câu hỏi của Bơ, câu Bơ nói sai và Thẻ Sự Thật.

    uv run python ../scripts/build_stock_tts.py --dry-run     # đếm câu, ký tự
    uv run python ../scripts/build_stock_tts.py               # gọi VOICE_PROVIDER, bỏ qua file chưa đổi

Đường dẫn phải khớp app/engine/stock_lines.py. `manifest.json` ghi hash của lời thoại để chỉ dựng lại câu đã sửa.
"""

from __future__ import annotations

from _common import ROOT  # thêm repo vào sys.path nên phải đứng trước

# isort: split
import argparse
import asyncio
import hashlib
import json
import os

from content.schema import load_bundle, load_stock

from app.engine.stock_lines import card_audio_ref, ku_audio_ref, misconception_audio_ref
from app.voice import make_voice
from fetch_stt_model import DEFAULT_DIR

PUBLIC = ROOT / "web" / "public"
BO, NARRATOR = "bo_v1", "narrator_v1"


def lines() -> list[tuple[str, str, str]]:
    """(đường dẫn công khai, giọng, lời thoại)"""
    bundle = load_bundle()
    out = [(f"/audio/stock/{BO}/{s.id}.mp3", BO, s.text) for s in load_stock().lines]
    for c in bundle.topic.concepts:
        out.append((f"/audio/anchor/{BO}/{c.concept_id}.mp3", BO, c.warmup.prompt))
        out += [(ku_audio_ref(k.ku_id), BO, k.naive_prompt) for k in c.knowledge_units]
    out += [
        (misconception_audio_ref(m.misconception_id), BO, m.statement)
        for m in bundle.misconceptions
        if m.type == "fake_fact"
    ]
    out += [(card_audio_ref(c.knowledge_card_id), NARRATOR, f"{c.rule_text} {c.example_text}") for c in bundle.cards]
    return out


async def main(args: argparse.Namespace) -> None:
    wanted = lines()
    print(f"{len(wanted)} câu, {sum(len(t) for _, _, t in wanted):,} ký tự")
    if args.dry_run:
        return
    voice = make_voice(args.provider, DEFAULT_DIR)
    manifest_path = PUBLIC / "audio" / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    built = 0
    for ref, voice_id, text in wanted:
        digest = hashlib.sha256(f"{voice.name}|{voice_id}|{text}".encode()).hexdigest()
        path = PUBLIC / ref.lstrip("/")
        if manifest.get(ref) == digest and path.exists():
            continue
        audio = b"".join([chunk async for chunk in voice.synthesize_stream(text, voice_id)])
        if not audio:
            raise SystemExit(f"Nhà cung cấp {voice.name!r} không trả âm thanh (giọng giả lập thì không dựng được)")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(audio)
        manifest[ref] = digest
        built += 1
        # Ghi sau mỗi file: đứt giữa chừng thì lần sau không phải trả tiền dựng lại từ đầu
        manifest_path.write_text(json.dumps(dict(sorted(manifest.items())), indent=1) + "\n")
    print(f"Đã dựng {built} file")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--provider", default=os.environ.get("VOICE_PROVIDER", "mock"))
    asyncio.run(main(parser.parse_args()))
