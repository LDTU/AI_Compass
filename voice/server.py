"""Giọng của Bơ trên GPU (không có GPU thì CPU, chậm hơn nhiều). Chỉ API gọi tới, trong mạng nội bộ của Docker.

`POST /say {"text", "voice"}` → sóng mono float32 48 kHz, chưa chỉnh gì: cao độ và nhịp nói chỉnh ở api/app/voice/speaker.py.
Không ghi log lời nói: trong đó có biệt danh của bé.
"""

from __future__ import annotations

import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np
import onnxruntime
from vieneu import Vieneu

PORT, MAX_CHARS = 8001, 600
logging.disable(logging.WARNING)
onnxruntime.disable_telemetry_events()  # mặc định thư viện gửi số liệu sử dụng về Microsoft
_tts = Vieneu()
_voices = {voice for _, voice in _tts.list_preset_voices()}
_one_at_a_time = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    timeout = 10

    def log_message(self, *args) -> None:
        pass

    def _reply(self, status: int, body: bytes = b"") -> None:
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        self._reply(200 if self.path == "/healthz" else 404)

    def do_POST(self) -> None:
        try:
            ask = json.loads(self.rfile.read(min(int(self.headers["Content-Length"]), 8 * MAX_CHARS)))
            text, voice = ask["text"], ask["voice"]
            if self.path != "/say" or not 0 < len(text) <= MAX_CHARS or voice not in _voices:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            return self._reply(400)
        try:
            with _one_at_a_time:
                samples = _tts.infer(text, voice=voice)
        except Exception as exc:  # lỗi gì của model cũng vậy: API tự chuyển sang giọng dự phòng
            print("say_failed", type(exc).__name__, flush=True)
            return self._reply(500)
        self._reply(200, np.asarray(samples, dtype="<f4").tobytes())


if __name__ == "__main__":
    _tts.infer("Chào bạn nhỏ!", voice="Trúc Ly")  # lượt đầu chậm vì còn dựng đồ thị tính
    print("voice_ready", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
