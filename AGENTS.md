# AGENTS.md

Standing instructions for every coding task in this repository. Read this file before starting any task and follow it unless the task explicitly says otherwise.

## 1. Product

Multi-vendor delivery platform for Adama, Ethiopia.

- Customers order from restaurants, groceries/shops and pharmacies; independent couriers deliver.
- Currency: ETB.
- Languages: English, Amharic, Afaan Oromo.
- No cash on delivery. Digital payments only.

## 2. Repo layout (monorepo)

```
backend/   FastAPI app, Celery worker, Alembic migrations
mobile/    Flutter workspace (melos): packages/core, apps/customer, apps/courier, apps/merchant
web/       pnpm + Turborepo: packages/ui, packages/api-client, apps/admin, apps/customer-web, apps/merchant-portal
infra/     docker-compose files, Caddy config, backup scripts
```

## 3. Backend rules

- Stack: Python 3.12, FastAPI, SQLAlchemy 2.x async, Alembic, Pydantic v2, PostgreSQL 16 + PostGIS, Redis 7, Celery.
- Code is organised by module under `backend/app/modules/<module>/` with `router.py`, `schemas.py`, `models.py`, `service.py`, `repository.py`. Routers contain no business logic.
- All money is stored as integer santim (1 ETB = 100 santim) in `BIGINT` columns. Never use float for money.
- All timestamps are timezone-aware UTC (`timestamptz`). Convert to `Africa/Addis_Ababa` only in the UI.
- Primary keys are UUIDv7. Every table has `created_at` and `updated_at`.
- Every schema change goes through an Alembic migration. Never call `create_all` outside tests.
- Every error response uses one envelope:

  ```json
  {"error": {"code": "SNAKE_CASE", "message": "human text", "details": {}, "request_id": "..."}}
  ```

  Raise `AppError` subclasses. Never raise a bare `HTTPException` in services.
- Every endpoint has explicit Pydantic request and response models. Never return ORM objects or dicts.
- Every write endpoint that creates money or orders accepts an `Idempotency-Key` header.
- Use `SELECT ... FOR UPDATE` (or optimistic version columns) whenever two actors can change the same order, payment or courier at the same time.
- External calls (SMS, payment, FCM, S3) go through an adapter interface with:
  - a fake implementation for dev and tests,
  - a timeout of 10s,
  - retries with backoff only for idempotent calls.
- Never log secrets, OTP codes in production, tokens, or full phone numbers (mask to `+2519******12`).
- Config comes only from environment variables read by pydantic-settings. The app refuses to start if a required variable is missing.

## 4. Testing rules

- pytest + pytest-asyncio + httpx `AsyncClient` against a real Postgres/PostGIS test database (docker). Not SQLite.
- Every new endpoint gets tests for:
  - success,
  - validation error,
  - unauthorised,
  - forbidden (wrong role),
  - not-found, where relevant.
- Run `make test` and `make lint` (ruff + mypy) before declaring a task done. Both must pass.

## 5. Flutter rules

- Flutter stable, Riverpod, go_router, dio, freezed/json_serializable, flutter_secure_storage, intl ARB files for `en`/`am`/`om`.
- Every screen handles loading, empty, error and offline states.
- No hard-coded strings in widgets.

## 6. Web rules

- Next.js App Router, TypeScript strict, Tailwind, TanStack Query.
- The API client is generated from the backend OpenAPI schema.
- Tokens live in httpOnly secure cookies only. Never in localStorage.
- Every page handles loading, empty and error states.

## 7. Definition of done

A task is done only when it includes:

1. Code.
2. Migration (if any schema change).
3. Tests.
4. Updated `.env.example` (if any new variable).
5. A short note appended to `CHANGELOG.md`.

Do not implement anything outside the task.

## 8. Git and CI/CD rules

- **Branches:** work on short-lived branches cut from `main` (e.g. `feat/order-checkout`, `fix/otp-expiry`). Never commit directly to `main`.
- **Merging:** changes reach `main` only through a pull request. CI must pass before merging.
- **Commit titles:** use the Conventional Commits format, `type(scope): summary`, e.g. `feat(orders): add idempotent checkout endpoint`. Types: `feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `ci`, `perf`, `build`.
- **No secrets in the repo:** no real credentials, API keys, tokens, private keys or `.env` files. Put new variables in `.env.example` with placeholder values. Real values live only in the deployment environment or CI secret store.
- **Build once, deploy everywhere:** each Docker image is built once in CI, tagged with the commit SHA, and the same image is promoted through every environment (dev, staging, production). Only environment variables differ between environments. Never rebuild an image per environment.
- **Backward-compatible migrations:** every database migration must work with both the new code and the previous release, so a release can be rolled back without rolling back the database. Use expand/contract:
  - add new columns or tables as nullable or with defaults first;
  - never rename or drop a column or table in the same release that stops using it; drop it in a later release once no deployed code reads it;
  - backfill data in a separate step, not inside a blocking migration.

## 9. Docker and dev workflow rules

- **Dockerfiles:** install packages with BuildKit cache mounts (`RUN --mount=type=cache,...`). Order the steps so that dependency files (lockfiles, manifests) are copied and installed before the application code is copied. A code change must never reinstall packages.
- **Adding a Python package:** edit `pyproject.toml`, then run `make lock && make sync` inside the running container. Do not rebuild the image for this.
- **Rebuilding:** run `make rebuild` only when a Dockerfile changes.
- **No hidden builds:** `make test`, `make lint` and `make ci` never trigger an image build.
