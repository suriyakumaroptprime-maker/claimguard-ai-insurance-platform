# syntax=docker/dockerfile:1
# ClaimGuard FastAPI backend (agents, RAG retrieval, ML model, observability).
# Configuration and secrets come from environment variables at runtime; none are baked in.

FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    HF_HOME=/app/.cache/huggingface \
    PATH="/app/.venv/bin:$PATH"

# libgomp1: LightGBM / ONNX Runtime; libgl1 + libglib2.0-0: OpenCV used by RapidOCR.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.12.4 /uv /uvx /bin/

WORKDIR /app

# 1. Runtime dependencies only (no dev/training groups); cached until pyproject.toml / uv.lock change.
COPY pyproject.toml uv.lock .python-version ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-default-groups --no-install-project

# 2. Download the BGE embedding model once at build time, then run offline.
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('BAAI/bge-small-en-v1.5')"
ENV HF_HUB_OFFLINE=1

# 3. Application code and runtime ML artifacts.
COPY README.md ./
# .dockerignore leaves out the ML training data/scripts and the RAG evaluation datasets.
COPY app ./app
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-default-groups

# Run as a non-root user; only uploads and evaluation outputs are writable.
RUN useradd --create-home --uid 10001 claimguard \
    && mkdir -p /app/uploads /app/app/rag/evaluation/results /app/app/rag/evaluation/datasets \
    && chown -R claimguard:claimguard /app/uploads /app/app/rag/evaluation /app/.cache
USER claimguard

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"

# One worker: claims run as in-process background tasks and metrics are per process.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
