# Container image of the read-only EBD MCP server (Build context: mcp/, i.e. `docker build mcp`).
# Modelled after Hochfrequenz/ahbicht-functions: python slim base + uv pinned via its published image.

# ---- stage 1: the data -- only *.json, no svg/dot/puml (images, diagrams are not served) -------------------
FROM python:3.15-slim AS data
WORKDIR /src
COPY data ./data
# *.outcomes.json are skipped too: the server computes outcomes itself (rebdhuhn); they are only used as test oracle
RUN mkdir -p /out && cd data \
    && find . -type f -name '*.json' ! -name '*.outcomes.json' -exec cp --parents {} /out/ \; \
    && test -f /out/format_versions.json

# ---- stage 2: the virtualenv with all runtime dependencies AND the project itself (non-editable) -----------
FROM python:3.15-slim AS build
WORKDIR /app
COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /uvx /bin/
ENV UV_PYTHON_DOWNLOADS=never \
    UV_PYTHON_PREFERENCE=only-system \
    UV_COMPILE_BYTECODE=0 \
    UV_LINK_MODE=copy
# dependencies first (cached layer as long as pyproject.toml/uv.lock are unchanged)
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
# then the project: src layout, installed into the venv (not editable) so that `ebd_mcp` imports without PYTHONPATH
COPY src ./src
RUN uv sync --locked --no-dev --no-editable

# ---- stage 3: runtime ---------------------------------------------------------------------------------------
FROM python:3.15-slim
WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" \
    EBD_DATA_DIR=/app/data

# Build metadata, surfaced by serverInfo.version (EBD_MCP_VERSION) and /healthz (data commit/date; the image has no .git)
ARG VERSION=0.0.0
ARG EBD_DATA_COMMIT=
ARG EBD_DATA_DATE=
ENV EBD_MCP_VERSION=${VERSION} \
    EBD_DATA_COMMIT=${EBD_DATA_COMMIT} \
    EBD_DATA_DATE=${EBD_DATA_DATE}

RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin ebd
COPY --from=build /app/.venv /app/.venv
COPY --from=data /out /app/data
USER 10001

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=4).status == 200 else 1)"]

CMD ["uvicorn", "ebd_mcp.server:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--forwarded-allow-ips", "*", "--proxy-headers"]
