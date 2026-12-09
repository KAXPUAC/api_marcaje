FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS builder

WORKDIR /app

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    UV_PYTHON_DOWNLOADS=0

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

FROM python:3.12-slim-bookworm AS runtime

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" \
    TZ=America/Guatemala \
    SQLITE_DB_PATH=/data/api_marcaje.sqlite3 \
    SQLITE_BACKUP_DIR=/backups \
    SQLITE_BACKUP_RETENTION=7 \
    API_WORKERS=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends tzdata \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 appuser \
    && mkdir -p /data /backups /app/logs \
    && chown -R appuser:appuser /data /backups /app/logs

COPY --from=builder /app/.venv /app/.venv
COPY . .

USER appuser

EXPOSE 8000

CMD ["sh", "-c", "exec fastapi run main.py --host 0.0.0.0 --port 8000 --workers \"${API_WORKERS:-1}\" --proxy-headers --forwarded-allow-ips \"${FORWARDED_ALLOW_IPS:-${TRUSTED_PROXY_IPS:-127.0.0.1}}\""]
