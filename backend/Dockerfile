# syntax=docker/dockerfile:1
# Stages:
#   uv       - base + uv; the stages that install dependencies start here
#   builder  - resolves runtime dependencies from uv.lock into /opt/venv
#   dev      - runtime + dev tools (pytest, ruff, mypy) in /opt/venv owned by the app user;
#              used by infra/docker-compose.dev.yml (which keeps /opt/venv in a volume)
#   runtime  - final, default target: runtime venv + app code only, no build or dev tools
#
# CI builds the default (runtime) target once per commit and promotes that image.
#
# uv's download cache is a BuildKit cache mount shared by builder and dev, so a
# lock change re-downloads only the packages that changed. The cache never
# ends up in an image layer. Needs BuildKit (docker buildx).

ARG UV_VERSION=0.13.13
ARG APP_UID=1000
ARG APP_GID=1000

# ---------------------------------------------------------------------------
# Base image is written literally (not via ARG) so Dependabot can update it.
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH=/opt/venv/bin:$PATH
WORKDIR /app

# ---------------------------------------------------------------------------
FROM base AS uv
ARG UV_VERSION
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
RUN pip install --no-cache-dir "uv==${UV_VERSION}"

# ---------------------------------------------------------------------------
FROM uv AS builder
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

# ---------------------------------------------------------------------------
# The app user owns /opt/venv and /opt/uv-cache so `make sync` (run as app in
# the dev containers) can update the venv volume and the uv cache volume.
# The chown is in the same RUN as the install, so the venv is not copied twice.
FROM uv AS dev
ARG APP_UID
ARG APP_GID
RUN groupadd --gid ${APP_GID} app \
    && useradd --uid ${APP_UID} --gid app --no-create-home --shell /usr/sbin/nologin app \
    && mkdir -p /opt/uv-cache \
    && chown app:app /opt/uv-cache
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project \
    && chown -R app:app /opt/venv
COPY --chown=app:app . .
USER app
EXPOSE 8000
CMD ["python", "-m", "app.server", "--reload"]

# ---------------------------------------------------------------------------
FROM base AS runtime
ARG APP_UID
ARG APP_GID
RUN groupadd --gid ${APP_GID} app \
    && useradd --uid ${APP_UID} --gid app --no-create-home --shell /usr/sbin/nologin app
COPY --from=builder /opt/venv /opt/venv
COPY --chown=app:app alembic.ini ./
COPY --chown=app:app alembic ./alembic
COPY --chown=app:app app ./app
# Start command of the single free-plan service on Render (render.yaml); unused elsewhere.
COPY --chown=app:app deploy/render-start.sh ./deploy/render-start.sh
USER app
EXPOSE 8000
# app.server: uvicorn with proxy headers trusted only from TRUSTED_PROXY_IPS.
CMD ["python", "-m", "app.server"]
