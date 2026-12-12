FROM node:24-alpine AS frontend-builder

ENV NEXT_TELEMETRY_DISABLED=1
WORKDIR /build

RUN corepack enable
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY frontend/package.json frontend/package.json
RUN pnpm install --frozen-lockfile --filter @greeninvest/web...

COPY frontend frontend
COPY scripts/prepare-brand.mjs scripts/prepare-brand.mjs
COPY assets/brand assets/brand
RUN pnpm --filter @greeninvest/web build

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    GREENINVEST_PUBLIC_MODE=1 \
    GREENINVEST_HOST=0.0.0.0 \
    GREENINVEST_CALCULATION_WORKERS=1

WORKDIR /app

RUN groupadd --system greeninvest \
    && useradd --system --gid greeninvest --create-home --home-dir /home/greeninvest greeninvest

COPY requirements.txt ./
RUN python -m pip install --upgrade pip \
    && python -m pip install --requirement requirements.txt

COPY --chown=greeninvest:greeninvest . .
COPY --from=frontend-builder --chown=greeninvest:greeninvest /build/frontend/out /app/frontend/out

USER greeninvest

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD ["python", "-c", "import os, urllib.request; port = os.getenv('PORT', os.getenv('GREENINVEST_PORT', '8000')); urllib.request.urlopen(f'http://127.0.0.1:{port}/api/health', timeout=3).read()"]

CMD ["python", "-m", "greeninvest.api.run"]
