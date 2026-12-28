"""Nghe và nói tiếng Việt ngay trên máy chủ này: tiếng của bé không gửi cho bên thứ ba nào.

Model nghe chưa học riêng giọng trẻ em và hay viết sai dấu ở cụm phân số, nên có hai lớp giúp: nhấn các cụm "ba phần tư",
"tử số"… lúc giải mã, rồi sửa thanh ở những từ chắc chắn là số ("một phần bà" thành "một phần ba").
Phần nói nằm ở speaker.py.
"""

from __future__ import annotations

import asyncio
import io
import math
import os
import re
import unicodedata
from collections.abc import AsyncIterator
from pathlib import Path

import av
import numpy as np
import sherpa_onnx

from app.voice.base import SttResult, VoiceError
from app.voice.speaker import Speaker, voice_key

RATE = 16_000
MAX_SECONDS = 16  # client dừng ở 15 giây; file khai ngắn mà dài thật thì chỉ đọc tới đây
_THREADS = 2
_CONTAINERS = {
    "audio/webm": "matroska",
    "audio/mp4": "mp4",
    "audio/ogg": "ogg",
    "audio/mpeg": "mp3",
    "audio/wav": "wav",
    "audio/aac": "aac",
}

_ONES = ["một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]
_TOPS = [*_ONES, "mười", *(f"mười {n}" for n in [*_ONES[:4], "lăm", *_ONES[5:]]), "hai mươi"]
_BOTTOMS = ["tư" if n == "bốn" else n for n in _TOPS[1:]]
_TERMS = ["tử số", "mẫu số", "phân số", "rút gọn", "quy đồng", "lớn hơn", "bé hơn", "bằng nhau", "cộng", "trừ"]
HOTWORDS = "/".join(
    [f"{a} phần {b}" for a in _TOPS for b in _BOTTOMS] + [f"{a} trên {b}" for a in _TOPS[:10] for b in _TOPS[1:10]] + _TERMS
).upper()
# 1,5 bỏ sót nhiều cụm; từ 4 trở lên bắt đầu bịa thêm mẫu số vào câu như "chia thành hai phần bằng nhau"
HOTWORD_SCORE = 2.0
_HUM = {"ừ", "ừm", "ờ", "ơ", "à"}


def _toneless(word: str) -> str:
    """Bỏ thanh nhưng giữ ă, â, ê, ô, ơ, ư: "tử" và "tư" như nhau, "tư" và "tu" thì khác."""
    marks = "\u0300\u0301\u0303\u0309\u0323"
    return unicodedata.normalize("NFC", "".join(c for c in unicodedata.normalize("NFD", word) if c not in marks))


_NUMBER = {_toneless(w): w for w in [*_ONES, "tư", "mười", "lăm"]} | {"ha": "hai"}  # "hạ phần sáu": rơi mất âm cuối
_TERM = {_toneless(w): w for w in ("tử", "mẫu")}
_PART = {"phần", "phân", "phận", "phẫn", "phấn"}
_SIGN = {"công": "cộng", "cổng": "cộng", "cống": "cộng", "cung": "cộng"} | {
    w: "trừ" for w in ("trư", "trữ", "trử", "trứ", "chừ", "chữ", "trưa")
}
_SIGN_HEARD = re.compile(
    rf"(?<=\bphần )({'|'.join(sorted(_BOTTOMS, key=len, reverse=True))}) ({'|'.join(_SIGN)})"
    rf"(?=(?: (?:đi|với|thêm|cho))? (?:{'|'.join(sorted(_TOPS, key=len, reverse=True))}) phần\b)"
)


def settle_tones(text: str) -> str:
    """Sửa thanh ở dạng <số> phần <số>, ở "cộng", "trừ" giữa hai phân số và ở "tử số", "mẫu số". Chỗ khác giữ nguyên
    lời bé."""
    words = text.split()
    numbers = [_NUMBER.get(_toneless(w)) for w in words]
    for i in range(1, len(words) - 1):
        top, bottom = numbers[i - 1], numbers[i + 1]
        if words[i : i + 2] == ["phân", "bài"]:  # "làm hai phần bài" thì vẫn là bài tập
            bottom = "bảy"
        if words[i] not in _PART or top is None or bottom is None:
            continue
        # Phải có ít nhất một bên nghe đúng là số, để "bà phần" hay "sau phần" không thành phân số
        if top == words[i - 1] or bottom == words[i + 1]:
            words[i - 1 : i + 2] = [top, "phần", bottom]
    for i in range(len(words) - 1):
        term = _TERM.get(_toneless(words[i]))
        # "từ số 3 đến số 5" thì đúng là "từ"
        if term and words[i + 1] == "số" and not (i + 2 < len(words) and numbers[i + 2]):
            words[i] = term
    return _SIGN_HEARD.sub(lambda m: f"{m[1]} {_SIGN[m[2]]}", " ".join(words))


def decode(audio: bytes, mime: str) -> np.ndarray:
    """Đoạn ghi âm → sóng mono 16 kHz, tất cả trong RAM."""
    container = _CONTAINERS.get(mime.split(";")[0].strip().lower())
    if container is None:
        raise VoiceError("mime")
    chunks: list[np.ndarray] = []
    try:
        with av.open(io.BytesIO(audio), format=container) as media:
            resampler = av.AudioResampler(format="fltp", layout="mono", rate=RATE)
            for frame in media.decode(audio=0):
                chunks += [part.to_ndarray()[0] for part in resampler.resample(frame)]
                if sum(map(len, chunks)) >= MAX_SECONDS * RATE:
                    break
            else:
                chunks += [part.to_ndarray()[0] for part in resampler.resample(None)]
    except (av.FFmpegError, IndexError, ValueError) as exc:
        raise VoiceError("decode") from exc
    if not chunks:
        raise VoiceError("decode")
    return np.concatenate(chunks)[: MAX_SECONDS * RATE]


class LocalVoice:
    name = "local"

    def __init__(self, models: Path, bo_voice_url: str = "") -> None:
        if not all((models / part / "source.txt").exists() for part in ("stt", "tts")):
            raise RuntimeError(f"Chưa có model nghe, nói ở {models}. Chạy: python3 scripts/fetch_voice_models.py")
        model_dir = models / "stt"
        self._recognizer = sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=str(model_dir / "encoder.int8.onnx"),
            decoder=str(model_dir / "decoder.onnx"),
            joiner=str(model_dir / "joiner.int8.onnx"),
            tokens=str(model_dir / "tokens.txt"),
            num_threads=_THREADS,
            decoding_method="modified_beam_search",
            max_active_paths=8,
            modeling_unit="bpe",
            bpe_vocab=str(model_dir / "bpe.vocab"),
            hotwords_score=HOTWORD_SCORE,
        )
        self.speaker = Speaker(models / "tts", bo_voice_url)
        self._slots = asyncio.Semaphore(max(1, (os.cpu_count() or 1) // _THREADS))

    async def transcribe(self, audio: bytes, mime: str, duration_ms: int, lang: str = "vi-VN") -> SttResult:
        async with self._slots:
            return await asyncio.to_thread(self._transcribe, audio, mime)

    def _transcribe(self, audio: bytes, mime: str) -> SttResult:
        samples = decode(audio, mime)
        # Nghe hai lượt: lượt nhấn từ khóa cho lời bé. Từ khóa làm lệch xác suất, nên độ tin cậy lấy ở lượt thường:
        # tiếng nói thật thường trên 0,7, còn im lặng hay tiếng ồn dưới 0,1
        boosted, plain = self._recognizer.create_stream(hotwords=HOTWORDS), self._recognizer.create_stream()
        for stream in (boosted, plain):
            stream.accept_waveform(RATE, samples)
        self._recognizer.decode_streams([boosted, plain])
        scores = plain.result.ys_log_probs
        confidence = math.exp(sum(scores) / len(scores)) if scores else 0.0
        text = settle_tones(re.sub(r"[^\w\s]", " ", boosted.result.text).lower())
        if _HUM.issuperset(text.split()):  # model hay nghe tiếng quạt, tiếng gõ thành "ừ" rất tự tin: thà hỏi lại
            confidence = 0.0
        return SttResult(text[:1].upper() + text[1:], confidence, len(samples) * 1000 // RATE)

    async def synthesize_stream(self, sentence: str, voice_id: str) -> AsyncIterator[bytes]:
        chunks = self.speaker.say(sentence, voice_id)
        while True:
            async with self._slots:
                chunk = await asyncio.to_thread(next, chunks, None)
            if chunk is None:
                return
            yield chunk

    def voice_key(self, voice_id: str) -> str:
        return voice_key(voice_id)
