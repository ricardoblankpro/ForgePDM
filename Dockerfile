FROM python:3.11-slim-bookworm AS python-base

FROM python-base AS build
COPY --from=ghcr.io/astral-sh/uv:0.7.8 /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock LICENSE ./
COPY src/forgepdm ./src/forgepdm
RUN uv sync --locked --no-dev --no-editable

FROM python-base
ENV PATH="/app/.venv/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FORGEPDM_DATABASE=/data/forgepdm.sqlite3 \
    FORGEPDM_FILE_ROOT=/data/files
RUN groupadd --gid 10001 forgepdm \
    && useradd --uid 10001 --gid 10001 --create-home forgepdm \
    && install -d -m 0700 -o forgepdm -g forgepdm /data /backups
WORKDIR /app
COPY --from=build /app/.venv ./.venv
COPY LICENSE ./
USER forgepdm

EXPOSE 8000
CMD ["uvicorn", "forgepdm.main:app", "--host", "0.0.0.0", "--port", "8000"]
