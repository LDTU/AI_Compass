# Giọng của Bơ trên GPU, khoảng 8 GB vì kèm CUDA. Chỉ dựng khi bật profile gpu (docker-compose.yml)
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /bin/uv
ENV PYTHONUNBUFFERED=1 UV_LINK_MODE=copy HF_HOME=/models HF_MODULES_CACHE=/tmp/hf NUMBA_CACHE_DIR=/tmp/numba
WORKDIR /srv/voice
COPY requirements.txt ./
RUN uv pip install --system --no-cache --index-strategy unsafe-best-match \
    --extra-index-url https://download.pytorch.org/whl/cu128 -r requirements.txt
COPY models.py ./
RUN python models.py
COPY server.py ./
RUN useradd --system --no-create-home app
USER app
ENV HF_HUB_OFFLINE=1
EXPOSE 8001
HEALTHCHECK --interval=15s --timeout=3s --start-period=120s CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8001/healthz', timeout=2)"]
CMD ["python", "server.py"]
