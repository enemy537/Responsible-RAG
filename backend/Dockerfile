# =============================================================================
# Dockerfile — Backend (FastAPI)
# =============================================================================
# Multi-stage: builder has build-essential for compiling deps;
# the runtime stage is a clean slim image with only what's needed.
#
# IMPORTANT: Only [project.dependencies] are installed — optional groups
# (openvino, scripts) and dev-dependencies are EXCLUDED from the image.
# This keeps the production image lean (no torch, no OpenVINO, no GPU libs).
# =============================================================================

FROM python:3.12-slim AS builder

# Build-time deps (compilers, etc.) — NOT in the final image
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        curl \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /usr/local/bin/

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN mkdir -p src \
    && uv pip install --system --no-cache -e . \
    && uv cache clean

# ── Reranker model ────────────────────────────────────────────────────────────
# Baked into the image so the backend never downloads it at runtime (no
# network needed, no first-chat delay, no writable cache volume). Its own
# stage: this ~0.6 GB layer is re-fetched only when the builder's
# dependency layer changes, not on every source change.
# Must match RERANKER_MODEL in backend/src/core/reranker.py (a test checks it).
FROM builder AS reranker-model
ARG RERANKER_MODEL=BAAI/bge-reranker-v2-m3-int8
RUN python -c "from fastembed.rerank.cross_encoder import TextCrossEncoder; \
TextCrossEncoder('${RERANKER_MODEL}', cache_dir='/opt/models')"

# ── Runtime ───────────────────────────────────────────────────────────────────
FROM python:3.12-slim AS app

# Only runtime-needed apt packages (no build-essential, no GPU libs)
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
        ffmpeg \
    && update-ca-certificates --fresh \
    && rm -rf /var/lib/apt/lists/*

# Copy installed Python packages from builder (includes compiled .so files)
COPY --from=builder /usr/local/lib/python3.12/site-packages/ /usr/local/lib/python3.12/site-packages/
COPY --from=builder /usr/local/bin/ /usr/local/bin/

# Owned by appuser (uid 1000, created below) in case fastembed writes cache metadata.
COPY --from=reranker-model --chown=1000:1000 /opt/models /opt/models
ENV RERANKER_CACHE_DIR=/opt/models

WORKDIR /app
COPY backend/app.py .
COPY backend/src/ ./src/
RUN mkdir -p /app/resources

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=30s --retries=3 \
    CMD curl --fail http://localhost:8000/api/v1/health || exit 1

RUN useradd --create-home --shell /bin/bash --uid 1000 appuser \
 && chown -R appuser:appuser /app
USER appuser

CMD ["uvicorn", "app:app", \
     "--host", "0.0.0.0", \
     "--port", "8000", \
     "--workers", "1", \
     "--no-server-header", \
     "--loop", "uvloop"]
