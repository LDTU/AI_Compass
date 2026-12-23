#!/bin/bash
# Dựng và chạy cả hệ thống ở chế độ dùng thử. Chạy lại bao nhiêu lần cũng được, dữ liệu cũ còn nguyên.
set -euo pipefail
cd "$(dirname "$0")/.."

[ -f .env ] || python3 scripts/gen_env.py
python3 - <<'PY'
import os
import pathlib
import re

want = {"DEMO_MODE": "true", "TEACHER_INVITE_CODE": "GIAOVIEN"}
if key := os.environ.get("LLM_API_KEY"):
    want |= {
        "LLM_PROVIDER": "openai_compatible",
        "LLM_BASE_URL": os.environ.get("LLM_BASE_URL") or "https://apihub.agnes-ai.com/v1",
        "LLM_API_KEY": key,
        "LLM_ANALYZER_MODEL": os.environ.get("LLM_ANALYZER_MODEL") or "agnes-3.0-flash",
        "LLM_SPEAKER_MODEL": os.environ.get("LLM_SPEAKER_MODEL") or "agnes-3.0-flash",
    }
env = pathlib.Path(".env")
text = env.read_text(encoding="utf-8")
for name, value in want.items():
    text = re.sub(rf"(?m)^{name}=.*$", lambda _, line=f"{name}={value}": line, text)
env.write_text(text, encoding="utf-8")
print("Bơ dùng AI thật" if key else "Bơ chạy giả lập (chưa có LLM_API_KEY)")
PY

docker_ready() { for _ in $(seq "$1"); do docker info >/dev/null 2>&1 && return; sleep 1; done; return 1; }
# Máy ảo vừa bật thì Docker còn đang khởi động
if ! docker_ready 40; then
  # Feature docker-in-docker chọn iptables kiểu cũ; nhân Linux mới chỉ còn nftables thì Docker không lên được
  sudo update-alternatives --set iptables /usr/sbin/iptables-nft
  sudo update-alternatives --set ip6tables /usr/sbin/ip6tables-nft
  sudo /usr/local/share/docker-init.sh true
  docker_ready 60 || { echo "Docker không khởi động được, xem /tmp/dockerd.log"; exit 1; }
fi

docker compose up -d --build --wait --wait-timeout 300 web
echo "Xong. Mở tab PORTS, bấm vào cổng 3000 (Học Trò AI)."
