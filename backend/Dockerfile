# Stages:
#   builder  - resolves runtime dependencies from uv.lock into /opt/venv
#   dev      - builder + dev tools (pytest, ruff, mypy); used by infra/docker-compose.dev.yml
#   runtime  - final, default target: runtime venv + app code only, no build or dev tools
#
# CI builds the default (runtime) target once per commit and promotes that image.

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
FROM base AS builder
ARG UV_VERSION
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
RUN pip install --no-cache-dir "uv==${UV_VERSION}"
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --no-cache

# ---------------------------------------------------------------------------
FROM builder AS dev
ARG APP_UID
ARG APP_GID
RUN uv sync --frozen --no-install-project --no-cache
RUN groupadd --gid ${APP_GID} app \
    && useradd --uid ${APP_UID} --gid app --no-create-home --shell /usr/sbin/nologin app
COPY --chown=app:app . .
USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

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
USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
