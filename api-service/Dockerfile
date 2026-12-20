# =============================================================================
# Stage 1: Build wheel/virtual environment with dependencies
# =============================================================================
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY api-service/requirements.txt ./requirements.txt
RUN pip install --upgrade pip && pip install -r requirements.txt

# =============================================================================
# Stage 2: Minimal production runtime image
# =============================================================================
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH="/app" \
    API_HOST=0.0.0.0 \
    API_PORT=3000

WORKDIR /app

# Create dedicated non-root user
RUN addgroup --system appgroup && adduser --system --ingroup appgroup appuser

COPY --from=builder /opt/venv /opt/venv
COPY common /app/common
COPY api-service/app /app/app

USER appuser

EXPOSE 3000

HEALTHCHECK --interval=10s --timeout=5s --start-period=15s --retries=5 \
    CMD python -c "import os, urllib.request, sys; port = os.getenv('API_PORT', '3000'); resp = urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=4); sys.exit(0 if resp.status == 200 else 1)"

CMD ["sh", "-c", "uvicorn app.main:app --host ${API_HOST:-0.0.0.0} --port ${API_PORT:-3000} --no-access-log"]
