FROM ghcr.io/astral-sh/uv:0.11.12 AS uv

# uv ve indirme önbelleği yalnızca derlemede bağlanır, görüntüye girmez; önbellek girince worker 1,4 GB büyüyordu.
# api, runner ve kurulum adımları: model yüklemez, küçük kalır.
FROM python:3.12-slim AS app
WORKDIR /srv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1 PATH=/srv/.venv/bin:$PATH
COPY pyproject.toml uv.lock .python-version ./
RUN --mount=from=uv,source=/uv,target=/bin/uv --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-install-project
RUN useradd -u 10001 -m app && mkdir -p /data/files && chown -R app /data
COPY migrations ./migrations
COPY app ./app
USER app

# worker ve model-init: Docling ve OCR burada.
FROM python:3.12-slim AS worker
WORKDIR /srv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1 PATH=/srv/.venv/bin:$PATH
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends libgomp1 \
    tesseract-ocr tesseract-ocr-tur tesseract-ocr-eng && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml uv.lock .python-version ./
RUN --mount=from=uv,source=/uv,target=/bin/uv --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --group ingest --no-install-project
RUN useradd -u 10001 -m app && mkdir -p /data/files && chown -R app /data
COPY migrations ./migrations
COPY app ./app
USER app
