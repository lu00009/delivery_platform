# Changelog

## Unreleased

- chore(infra): add local development stack: `infra/docker-compose.dev.yml` (PostGIS 16, Redis 7, MinIO with `public-media`/`private-docs` bucket init, api, Celery worker and beat), multi-stage `backend/Dockerfile` with a uv-locked environment, pinned `backend/pyproject.toml` + `uv.lock`, root `Makefile` (`up`, `down`, `logs`, `migrate`, `makemigration`, `test`, `lint`, `shell`), `.env.example` (host ports configurable; DB/Redis default to 5433/6380), async Alembic setup with no migrations yet, and a minimal FastAPI app exposing `GET /health`.
