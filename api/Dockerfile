# Build context là gốc repo: API cần cả thư mục content/ và scripts/
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1 PYTHONPATH=/srv PATH=/srv/api/.venv/bin:$PATH
WORKDIR /srv/api
COPY api/pyproject.toml api/uv.lock ./
RUN uv sync --frozen --no-dev
COPY scripts/fetch_voice_models.py /srv/scripts/
RUN python /srv/scripts/fetch_voice_models.py
COPY content /srv/content
COPY scripts /srv/scripts
COPY api /srv/api
# API dùng khuôn và bộ kiểm toán bài học ở /srv/content
ENV PYTHONPATH=/srv
RUN useradd --system --no-create-home app
USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/healthz', timeout=2)"]
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
