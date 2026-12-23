"""Trang chờ ở cổng 3000 trong lúc ứng dụng đang dựng: hiện tiến độ, hiện lỗi, xong thì tự vào ứng dụng.

python3 progress.py <file log>    # có file <file log>.failed nghĩa là đã hỏng
"""

import html
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

LOG = Path(sys.argv[1])
FAILED = Path(f"{LOG}.failed")
PAGE = """<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Đang chuẩn bị demo</title>
<style>body{{font:18px/1.5 system-ui,sans-serif;max-width:52rem;margin:3rem auto;padding:0 1rem}}
pre{{background:#f4f4f0;padding:1rem;border-radius:8px;font-size:13px;white-space:pre-wrap;overflow-wrap:anywhere}}</style>
<main><h1>{title}</h1><p>{note}</p><pre>{tail}</pre></main>
<script>setInterval(async () => {{
  try {{
    const r = await fetch("/", {{ cache: "no-store" }});
    if (r.ok && !r.headers.has("X-Demo-Waiting")) return location.reload();
    if (r.ok) document.querySelector("main").innerHTML =
      new DOMParser().parseFromString(await r.text(), "text/html").querySelector("main").innerHTML;
  }} catch {{}}
}}, 4000)</script></html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        log = LOG.read_text(encoding="utf-8", errors="replace") if LOG.exists() else ""
        lines = [line for line in re.sub(r"\x1b\[[0-9;?]*[A-Za-z]|\r", "", log).splitlines() if line.strip()]
        if FAILED.exists():
            title, note, keep = "Demo không khởi động được", "Chụp cả trang này gửi lại để xem lỗi.", 60
        else:
            title, keep = "Đang chuẩn bị demo", 12
            note = "Lần đầu mất khoảng 5–10 phút. Cứ để trang này mở, xong sẽ tự vào ứng dụng."
        body = PAGE.format(title=title, note=note, tail=html.escape("\n".join(lines[-keep:]))).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Demo-Waiting", "1")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args) -> None:
        pass


ThreadingHTTPServer(("127.0.0.1", 3000), Handler).serve_forever()
