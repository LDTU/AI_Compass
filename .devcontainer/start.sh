#!/bin/bash
# Dựng và chạy cả hệ thống ở chế độ dùng thử. Chạy lại bao nhiêu lần cũng được, dữ liệu cũ còn nguyên.
set -euo pipefail
cd "$(dirname "$0")/.."

LOG=/tmp/hoctroai.log
rm -f "$LOG.failed"
exec > >(tee "$LOG") 2>&1

# Cổng 3000 mở ngay khi máy ảo bật, sớm hơn ứng dụng vài phút: cho nó một trang chờ thay vì lỗi 502
waiting_page() {
  pkill -f .devcontainer/progress.py || true
  setsid nohup python3 .devcontainer/progress.py "$LOG" >/dev/null 2>&1 < /dev/null &
}
waiting_page
failed() {
  docker compose ps -a || true
  docker compose logs --tail 25 --no-color || true
  sleep 1  # để tee ghi xong
  touch "$LOG.failed"
  waiting_page
}
trap failed ERR

[ -f .env ] || python3 scripts/gen_env.py
python3 - <<'PY'
import os
import pathlib
import re

want = {"DEMO_MODE": "true", "TEACHER_INVITE_CODE": "GIAOVIEN", "LLM_PROVIDER": "mock", "LLM_API_KEY": "",
        "VOICE_PROVIDER": "local"}
if key := os.environ.get("LLM_API_KEY"):
    want |= {
        "LLM_PROVIDER": "openai_compatible",
        "LLM_BASE_URL": os.environ.get("LLM_BASE_URL") or "https://apihub.agnes-ai.com/v1",
        "LLM_API_KEY": key,
        "LLM_ANALYZER_MODEL": os.environ.get("LLM_ANALYZER_MODEL") or "agnes-3.0-flash",
        "LLM_AUTHORING_MODEL": os.environ.get("LLM_AUTHORING_MODEL") or "",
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
  docker_ready 60 || { tail -20 /tmp/dockerd.log; echo "Docker không khởi động được"; false; }
fi

docker compose --progress plain build
docker compose up -d --wait --wait-timeout 300 api
pkill -f .devcontainer/progress.py || true  # nhường cổng 3000 cho ứng dụng
docker compose up -d publisher
docker compose up -d --wait --wait-timeout 60 web
echo "Xong. Mở tab PORTS, bấm vào cổng 3000 (Học Trò AI)."
