"""Tiếng của Bơ, tổng hợp ngay trên máy chủ của mình.

Bơ nói bằng dịch vụ `voice/` (VieNeu-TTS, nên có GPU). Dịch vụ tắt, chậm hoặc trả tiếng hỏng thì câu đó dùng giọng Piper
trong tiến trình này, nên Bơ không bao giờ mất tiếng. Thẻ Sự Thật luôn dùng Piper: nghe ra là người khác nói.
Piper phiên âm bằng bảng âm tiết nên không cần espeak-ng (GPL)."""

from __future__ import annotations

import io
import re
import time
from collections.abc import Iterator
from pathlib import Path

import av
import httpx
import numpy as np
import sherpa_onnx

from app.core import logging as log
from app.voice.base import VoiceError
from app.voice.spoken import spoken

VERSION = 2  # tăng khi đổi model hay cách đọc trong spoken.py, để build_stock_tts.py dựng lại tiếng
# Piper: (nâng cao độ, tốc độ nói). Bơ là quả bơ nhỏ tuổi; Thẻ Sự Thật trầm và chậm hơn để nghe ra là người khác
VOICES = {"bo_v2": (1.12, 0.95), "narrator_v1": (0.94, 0.92)}
# Dịch vụ voice/: (giọng gốc, nâng cao độ và âm sắc cho ra tiếng bé, nhịp nói so với giọng gốc)
SERVED = {"bo_v2": ("Trúc Ly", 1.20, 0.95)}
_SERVED_RATE = 48_000
_WAIT_S = 4.0  # câu dài nhất mất khoảng 1 giây trên GPU
_REST_S = 30.0  # dịch vụ vừa hỏng thì nghỉ chừng này rồi mới hỏi lại, để bé không phải chờ ở từng câu
_SYLLABLE_S = (0.1, 0.65)  # tiếng gốc ngắn hoặc dài quá mức này là model nuốt chữ hoặc lảm nhảm
_MP3_RATE, _MP3_BITRATE = 24_000, 32_000
_SENTENCE = re.compile(r"[^.!?…]+[.!?…]*")
_TOKEN = re.compile(r"[^\W\d_]+|[,.!?:;]")


def voice_key(voice_id: str) -> str:
    return f"local-{VERSION}|{voice_id}|{SERVED.get(voice_id) or VOICES[voice_id]}"


class Speaker:
    def __init__(self, model_dir: Path, service: str = "") -> None:
        self._service = httpx.Client(base_url=service, timeout=_WAIT_S) if service else None
        self._resting_until = 0.0
        self.spare = True  # cho phép Piper nói thay Bơ; lúc dựng tiếng tĩnh thì không
        lines = (model_dir / "lexicon-vi.txt").read_text(encoding="utf-8").splitlines()
        self._sounds = {word: sound.replace(" ", "") for word, sep, sound in (x.partition(" || ") for x in lines) if sep}
        vits = sherpa_onnx.OfflineTtsVitsModelConfig(
            model=str(model_dir / "model.onnx"),
            tokens=str(model_dir / "tokens.txt"),
            noise_scale=0.5,
            noise_scale_w=0.333,
        )
        model = sherpa_onnx.OfflineTtsModelConfig(vits=vits, num_threads=1)
        self._tts = sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(model=model))

    def say(self, text: str, voice_id: str) -> Iterator[bytes]:
        """MP3 của từng câu. Có từ không đọc được thì VoiceError trước khi phát tiếng nào: thà im còn hơn nói thiếu từ."""
        pitch, pace = VOICES[voice_id]
        sentences = [(s, self._phonemes(s)) for s in _SENTENCE.findall(spoken(text))]
        for sentence, phonemes in sentences:
            if not phonemes:
                continue
            if voice_id in SERVED and (served := self.serve(sentence, voice_id)):
                yield served
                continue
            if voice_id in SERVED and not self.spare:
                raise VoiceError("voice_service")
            config = sherpa_onnx.GenerationConfig()
            config.speed = pace / pitch
            # Đưa phiên âm thẳng vào model. Để sherpa tự tra bảng thì gặp từ lạ nó in cả từ đó ra log
            config.phoneme_codepoints = [[ord(c) for c in phonemes]]
            audio = self._tts.generate("", config)
            # Phát nhanh hơn `pitch` lần: cao độ và âm sắc cùng nâng nên nghe như trẻ nhỏ
            yield _mp3(np.asarray(audio.samples, dtype=np.float32), round(audio.sample_rate * pitch))

    def serve(self, sentence: str, voice_id: str) -> bytes | None:
        """Một câu bằng giọng của dịch vụ, hoặc None để dùng Piper."""
        if self._service is None or time.monotonic() < self._resting_until:
            return None
        preset, pitch, pace = SERVED[voice_id]
        try:
            answer = self._service.post("/say", json={"text": sentence.strip(), "voice": preset})
            answer.raise_for_status()
        except httpx.HTTPError as exc:
            self._resting_until = time.monotonic() + _REST_S
            log.warning("voice_service_down", error=type(exc).__name__)
            return None
        samples = np.frombuffer(answer.content, dtype="<f4")
        syllables = len(sentence.split())
        low, high = _SYLLABLE_S
        if not low * syllables < len(samples) / _SERVED_RATE < high * syllables + 1:
            log.warning("voice_service_odd_length", syllables=syllables, ms=len(samples) * 1000 // _SERVED_RATE)
            return None
        return _mp3(samples, round(_SERVED_RATE * pitch), pace / pitch)

    def _phonemes(self, sentence: str) -> str:
        tokens = _TOKEN.findall(sentence)
        out: list[str] = []
        for i, token in enumerate(tokens):
            if not token.isalpha():
                out.append(token)
            elif sound := self._sound(token):
                out.append(f" {sound}")
            elif token[0].isupper() and (i or tokens[1:2] == ["ơi"]):  # biệt danh kiểu "Anna": gọi "bạn nhỏ"
                if not (i and tokens[i - 1][0].isupper() and self._sound(tokens[i - 1]) is None):
                    out.append(f" {self._sounds['bạn']} {self._sounds['nhỏ']}")
            else:
                raise VoiceError("unknown_word")
        text = "".join(out).strip()
        return text if any(c.isalpha() for c in text) else ""

    def _sound(self, word: str) -> str | None:
        word = word.lower()
        return self._sounds.get(word) or self._sounds.get(re.sub(r"(.)\1{2,}", r"\1", word))  # "hayyyy" đọc là "hay"


def _paced(frame: av.AudioFrame, tempo: float) -> list[av.AudioFrame]:
    if tempo == 1:
        return [frame]
    graph = av.filter.Graph()
    source = graph.add_abuffer(format="fltp", layout="mono", sample_rate=frame.sample_rate)
    graph.link_nodes(source, graph.add("atempo", str(tempo)), graph.add("abuffersink")).configure()
    graph.push(frame)
    graph.push(None)
    out = []
    while True:
        try:
            out.append(graph.pull())
        except (av.BlockingIOError, av.EOFError):
            return out


def _mp3(x: np.ndarray, rate: int, tempo: float = 1.0) -> bytes:
    """`tempo` đổi nhịp nói mà giữ nguyên cao độ."""
    loud = np.flatnonzero(np.abs(x) > 0.004)
    if not len(loud):
        raise VoiceError("silent")
    edge = rate // 40
    x = np.concatenate([x[max(0, loud[0] - edge) : loud[-1] + edge], np.zeros(rate // 5, np.float32)])  # nghỉ 0,2 giây
    x *= min(0.89 / np.abs(x).max(), 0.16 / np.sqrt((x**2).mean()))
    buffer = io.BytesIO()
    # Bỏ phần đầu file để các câu nối đuôi nhau vẫn là một file MP3 phát được
    with av.open(buffer, "w", format="mp3", options={"write_xing": "0", "id3v2_version": "0"}) as media:
        stream = media.add_stream("libmp3lame", rate=_MP3_RATE, layout="mono")
        stream.codec_context.bit_rate = _MP3_BITRATE
        frame = av.AudioFrame.from_ndarray(x[None], format="fltp", layout="mono")
        frame.sample_rate = rate
        fit = av.AudioResampler(format="s16p", layout="mono", rate=_MP3_RATE, frame_size=1152)
        for part in [p for f in [*_paced(frame, tempo), None] for p in fit.resample(f)]:
            media.mux(stream.encode(part))
        media.mux(stream.encode(None))
    return buffer.getvalue()
