"""Nghe và nói tiếng Việt trên máy chủ (app/voice/local.py). Phần cần model chỉ chạy khi đã `fetch_voice_models.py`."""

from __future__ import annotations

import io
import sys
import threading
import wave
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import av
import numpy as np
import pytest

from app.core.config import REPO_ROOT
from app.engine.math_check import normalize
from app.engine.turn_engine import STT_MIN_CONFIDENCE
from app.voice import VoiceError, make_voice, read_out
from app.voice.local import MAX_SECONDS, RATE, decode, settle_tones
from app.voice.speaker import SERVED, VOICES, Speaker, _mp3
from app.voice.spoken import number, spoken

sys.path.append(str(REPO_ROOT / "scripts"))
from fetch_voice_models import DEFAULT_DIR, bpe_vocab

CLIP = Path(__file__).parent / "fixtures" / "ba-phan-bay.wav"
needs_model = pytest.mark.skipif(
    not (DEFAULT_DIR / "tts" / "source.txt").exists(), reason="chưa tải model: scripts/fetch_voice_models.py"
)


@pytest.fixture(scope="module")
def voice():
    return make_voice("local", DEFAULT_DIR)


def wav(samples: np.ndarray) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((samples * 32_000).astype("<i2").tobytes())
    return out.getvalue()


def recorded(container: str, codec: str) -> bytes:
    """Đoạn mẫu được nén như trình duyệt vẫn làm: Chrome gửi WebM/Opus, Safari gửi MP4/AAC."""
    out = io.BytesIO()
    with av.open(io.BytesIO(CLIP.read_bytes())) as source, av.open(out, "w", format=container) as target:
        stream = target.add_stream(codec, rate=48_000)
        stream.codec_context.layout = "mono"
        for frame in source.decode(audio=0):
            target.mux(stream.encode(frame))
        target.mux(stream.encode(None))
    return out.getvalue()


@pytest.mark.parametrize(
    ("heard", "said"),
    [
        ("một phần bà bé hơn một phần hai", "một phần ba bé hơn một phần hai"),
        ("hai phân tử bằng một phần hai", "hai phần tư bằng một phần hai"),
        ("hai phần năm cộng một phân nằm", "hai phần năm cộng một phần năm"),
        ("mười một phần mười hai", "mười một phần mười hai"),
        ("từ số ở trên mâu số ở dưới", "tử số ở trên mẫu số ở dưới"),
        ("một phần hai công một phần sáu bằng bốn phần sáu", "một phần hai cộng một phần sáu bằng bốn phần sáu"),
        ("bảy phần mười hai trưa đi hai phần mười hai", "bảy phần mười hai trừ đi hai phần mười hai"),
        ("ba phần bảy bé hơn năm phân bài", "ba phần bảy bé hơn năm phần bảy"),
        ("quy đồng thì được hạ phần sáu", "quy đồng thì được hai phần sáu"),
        # Lời không phải phân số thì giữ nguyên
        ("con làm hai phần bài tập", "con làm hai phần bài tập"),
        ("một phần mười hay lớn hơn", "một phần mười hay lớn hơn"),
        ("nhà hạ phần giá", "nhà hạ phần giá"),
        ("ăn hai phần ba cung điện", "ăn hai phần ba cung điện"),
        ("chữ này là một phần ba", "chữ này là một phần ba"),
        ("bà ăn hai phần bánh", "bà ăn hai phần bánh"),
        ("chia thành hai phần bằng nhau", "chia thành hai phần bằng nhau"),
        ("bà phần sau", "bà phần sau"),
        ("đếm từ số ba đến số năm", "đếm từ số ba đến số năm"),
        ("", ""),
    ],
)
def test_settle_tones(heard, said):
    assert settle_tones(heard) == said


@pytest.mark.parametrize(
    ("container", "codec", "mime"), [("webm", "libopus", "audio/webm;codecs=opus"), ("mp4", "aac", "audio/mp4")]
)
def test_decode_browser_formats(container, codec, mime):
    samples = decode(recorded(container, codec), mime)
    assert samples.dtype == np.float32
    assert abs(len(samples) - len(decode(CLIP.read_bytes(), "audio/wav"))) < RATE // 10


def test_decode_refuses_what_is_not_audio():
    for blob, mime in [(b"mock:abc", "audio/webm"), (b"", "audio/mp4"), (CLIP.read_bytes(), "video/webm")]:
        with pytest.raises(VoiceError):
            decode(blob, mime)


def test_decode_stops_at_the_limit():
    """Client khai 2 giây nhưng gửi 40 giây: không đọc hết."""
    assert len(decode(wav(np.zeros(40 * RATE)), "audio/wav")) == MAX_SECONDS * RATE


def test_missing_model_says_what_to_run(tmp_path):
    with pytest.raises(RuntimeError, match="fetch_voice_models"):
        make_voice("local", tmp_path)


def test_bpe_vocab_reads_pieces_and_scores():
    piece = b"\x0a\x03\xe2\x96\x81" + b"\x15\x00\x00\xc0\xbf" + b"\x18\x01"  # "▁", điểm -1.5, kiểu 1
    assert bpe_vocab(b"\x0a" + bytes([len(piece)]) + piece) == "▁\t-1.5\n"


@needs_model
@pytest.mark.parametrize(("container", "codec", "mime"), [("webm", "libopus", "audio/webm"), ("mp4", "aac", "audio/mp4")])
async def test_hears_fractions(voice, container, codec, mime):
    heard = await voice.transcribe(recorded(container, codec), mime, 0)
    assert heard.text == "Ba phần bảy bé hơn năm phần bảy"
    assert [str(f) for f in normalize(heard.text)[1]] == ["3/7", "5/7"]
    assert heard.confidence > STT_MIN_CONFIDENCE
    assert 1500 < heard.audio_ms < 4000


@needs_model
async def test_silence_and_noise_are_not_trusted(voice):
    """Bơ phải hỏi lại chứ không đoán: độ tin cậy dưới ngưỡng của turn_engine."""
    rng = np.random.default_rng(1)
    knocks = (rng.random(3 * RATE) > 0.9995) * 0.8
    for samples in (np.zeros(2 * RATE), *(rng.normal(size=3 * RATE) * loud for loud in (0.005, 0.02, 0.05)), knocks):
        assert (await voice.transcribe(wav(samples), "audio/wav", 0)).confidence < STT_MIN_CONFIDENCE


# ---------- nói ----------


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("1/3 > 1/4", "một phần ba lớn hơn một phần tư"),
        ("5/12 − 1/6 = 3/12", "năm phần mười hai trừ một phần sáu bằng ba phần mười hai"),
        ("2 + 3 = 5, còn 4 - 1 = 3", "hai cộng ba bằng năm, còn bốn trừ một bằng ba"),
        ("3/4-1/4=2/4", "ba phần tư trừ một phần tư bằng hai phần tư"),
        ("111/200", "một trăm mười một phần hai trăm"),
        ("Gọi 111 nha", "Gọi một một một nha"),
        ("Cún12 ơi, 50% là một nửa", "Cún mười hai ơi, năm mươi phần trăm là một nửa"),
        ("Bơ là AI, ai cũng biết!", "Bơ là ây ai, ai cũng biết!"),
        ("Cả 2 và 3 đều nhân với 3", "cả số hai và số ba đều nhân với ba"),
        ("cả 1/2 và 1/3", "cả một phần hai và một phần ba"),
        ("Bơ viết “tử số” (số ở trên)…", "Bơ viết tử số số ở trên…"),
    ],
)
def test_spoken(text, words):
    assert spoken(text).lower() == words.lower()


def test_numbers_read_like_a_teacher():
    said = {15: "mười lăm", 21: "hai mươi mốt", 24: "hai mươi tư", 40: "bốn mươi", 105: "một trăm linh năm"}
    assert {n: number(n) for n in said} == said


async def say(voice, text: str, voice_id: str = "bo_v2") -> bytes:
    return b"".join([chunk async for chunk in voice.synthesize_stream(text, voice_id)])


@needs_model
@pytest.mark.parametrize("voice_id", VOICES)
async def test_bo_can_hear_what_it_says(voice, voice_id):
    audio = await say(voice, "Bơ nhớ rồi. Ba phần bảy bé hơn năm phần bảy!", voice_id)
    heard = await voice.transcribe(audio, "audio/mpeg", 0)
    assert [str(f) for f in normalize(heard.text)[1]] == ["3/7", "5/7"]
    assert 2000 < heard.audio_ms < 8000


@needs_model
async def test_words_it_cannot_read_never_reach_the_log(voice, capfd):
    """Biệt danh lạ đọc thành "bạn nhỏ"; câu có từ lạ thì không có tiếng, chứ không nói thiếu từ."""
    assert await say(voice, "Cảm ơn Wendyx nha!")
    assert await say(voice, "Wendyx ơi, dạy Bơ nha!")
    for text in ("Bơ thích chocolate lắm.", "Okay, Bơ hiểu rồi."):
        with pytest.raises(VoiceError):
            await say(voice, text)
    assert await say(voice, "...") == b""
    # Từ lạ nằm trong lời bé được trích thì bỏ phần trích, vẫn nói phần còn lại
    assert await read_out(voice, "Bơ chọn 1/3 vì bạn nhỏ bảo: “ok phần bằng nhau” đó!", "bo_v2")
    with pytest.raises(VoiceError):
        await read_out(voice, "Okay, vì bạn nhỏ bảo: “phần bằng nhau” đó!", "bo_v2")
    assert "wendyx" not in "".join(capfd.readouterr()).lower()


# ---------- giọng riêng của Bơ (dịch vụ voice/) ----------


@pytest.fixture
def service():
    """Dịch vụ giả: trả `body` với mã `status`, ghi lại câu được nhờ đọc."""

    class Fake(BaseHTTPRequestHandler):
        body, status, asked = b"", 200, []

        def do_POST(self) -> None:
            self.asked.append(self.rfile.read(int(self.headers["Content-Length"])).decode())
            self.send_response(self.status)
            self.send_header("Content-Length", str(len(self.body)))
            self.end_headers()
            self.wfile.write(self.body)

        def log_message(self, *args) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    Fake.url = f"http://127.0.0.1:{server.server_port}"
    yield Fake
    server.shutdown()
    server.server_close()


def tone(seconds: float, rate: int = 48_000) -> np.ndarray:
    return (0.3 * np.sin(2 * np.pi * 300 * np.arange(int(seconds * rate)) / rate)).astype("<f4")


def test_pace_changes_length_but_not_pitch():
    plain, slow = (decode(_mp3(tone(2), 48_000, tempo), "audio/mpeg") for tempo in (1.0, 0.8))
    assert len(slow) / RATE == pytest.approx(2 / 0.8 + 0.2, abs=0.15)
    for x in (plain, slow):
        x = x[RATE // 4 : RATE // 4 + RATE]
        assert np.abs(np.fft.rfft(x)).argmax() == pytest.approx(300, abs=3)


@needs_model
def test_bo_speaks_with_its_own_voice_and_the_card_does_not(service):
    speaker = Speaker(DEFAULT_DIR / "tts", service.url)
    service.body = tone(1.5).tobytes()
    _, pitch, pace = SERVED["bo_v2"]
    (audio,) = speaker.say("Ba phần tư là bao nhiêu?", "bo_v2")
    assert len(decode(audio, "audio/mpeg")) / RATE == pytest.approx(1.5 / pace + 0.2 / (pace / pitch), abs=0.25)
    assert "Ba phần tư" in service.asked[0]
    assert list(speaker.say("Ba phần tư.", "narrator_v1"))
    assert len(service.asked) == 1


@needs_model
@pytest.mark.parametrize(("status", "seconds"), [(500, 1.5), (200, 0.05), (200, 30)], ids=["hỏng", "nuốt chữ", "lảm nhảm"])
def test_bad_service_falls_back_to_the_spare_voice(service, status, seconds):
    service.status, service.body = status, tone(seconds).tobytes()
    speaker = Speaker(DEFAULT_DIR / "tts", service.url)
    assert len(list(speaker.say("Bơ nhớ rồi. Cảm ơn bạn nhỏ!", "bo_v2"))) == 2
    assert len(service.asked) == (1 if status == 500 else 2)  # hỏng thì nghỉ, không bắt bé chờ lại ở câu sau
    speaker.spare = False
    with pytest.raises(VoiceError):
        list(speaker.say("Bơ nhớ rồi.", "bo_v2"))


@needs_model
def test_unreachable_service_falls_back():
    assert list(Speaker(DEFAULT_DIR / "tts", "http://127.0.0.1:9").say("Bơ nhớ rồi.", "bo_v2"))
