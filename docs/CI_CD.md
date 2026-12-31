# CI/CD

How code gets from a branch to `main`, what CI checks, and how to run the same checks on your machine. The test server on Render, and test builds of the mobile apps, are described in [DEPLOY_RENDER.md](DEPLOY_RENDER.md). The Environments below are created now so later prompts can use them.

## Branches, commits and pull requests

- Cut a short-lived branch from `main`, named `<type>/<short-topic>`:
  - `feat/order-checkout`, `fix/otp-expiry`, `refactor/payment-adapter`, `ci/sast-js`, `docs/api-errors`, `chore/bump-ruff`.
  - Use the same types as commit titles: `feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `ci`, `perf`, `build`.
- Commit titles follow Conventional Commits: `type(scope): summary`, e.g. `feat(orders): add idempotent checkout endpoint`.
- Never push to `main`. Open a pull request. The PR template asks for the prompt number, testing notes, whether a migration is included, and the checklist.
- PRs are squash-merged, so the **PR title** becomes the commit on `main`. Write it in Conventional Commits format.
- The branch is deleted automatically after merge.

## Running the checks locally

| Command | What it does |
| --- | --- |
| `make hooks` | One-time: installs [pre-commit](https://pre-commit.com) (via `uv tool install`) and the git hook. After that, every `git commit` runs ruff, ruff-format, end-of-file-fixer, check-yaml and gitleaks on the staged files. Requires [uv](https://docs.astral.sh/uv/) on the host. |
| `pre-commit run --all-files` | Runs the same hooks on the whole repo. |
| `make ci` | Runs the **backend** CI steps (`backend/scripts/ci.sh`: ruff, ruff format --check, mypy, alembic upgrade/check/reversibility, pytest with coverage) **inside the running dev `api` container**. It never builds an image: if the dev stack is not running it prints `run make up first` and exits 1. It exits non-zero if any step fails. Coverage lands in `backend/coverage.xml` and `backend/htmlcov/`. |
| `make tokens` | Regenerates the design-token files (`design/tokens/build/`) and runs the contrast check. Needs only `python3` on the host. |
| `make lint`, `make test` | Faster subsets that run against the dev stack. `make test` starts `db` and `redis` if needed (never builds the image) and uses a separate `<db>_test` database, recreated and migrated each run; your dev data is untouched. |

### Changing backend dependencies

**After changing dependencies run `make lock && make sync`. Rebuild the image only when `backend/Dockerfile` changes.**

1. Edit `backend/pyproject.toml` (pin an exact version).
2. `make lock` runs `uv lock` in the running `api` container and updates `backend/uv.lock`.
3. `make sync` runs `uv sync --frozen` in the `api` container, then restarts `api`, `worker` and `beat`.

This works because the dev stack (`infra/docker-compose.dev.yml`) keeps two named volumes, shared by api, worker and beat:

- `backend-venv` at `/opt/venv` holds the virtualenv. It is filled from the image when first created, and `make sync` updates it in place.
- `uv-cache` at `/opt/uv-cache` (`UV_CACHE_DIR`) holds uv's download cache, so a sync downloads only new or changed packages.

The dev containers run as the non-root `app` user, which is why the cache is not at `/root/.cache/uv`. The image builds also keep uv's cache, in a BuildKit cache mount, so a rebuild after a lock change downloads only what changed. That requires `docker buildx` (Ubuntu: `sudo apt-get install docker-buildx`).

Commit `pyproject.toml` and `uv.lock` together. After pulling a branch that changed `uv.lock`, run `make sync`. If the venv volume ever gets out of step with the image (for example after the Python base image changes): `make down && docker volume rm delivery-dev_backend-venv && make up`.

The production (`runtime`) image is unaffected: no volumes, no dev tools, built in CI.

### CI checks and the dev database

`make ci` does not touch your dev database. It sets `CI_USE_TEST_DATABASE=1`, so `scripts/ci.sh` first points `DATABASE_URL` at the separate `<db>_test` database (the one `make test` uses) and recreates it empty. The reversibility step runs `alembic downgrade base`, which drops every table, so it only ever runs against that throwaway database. Tests use Redis database 15, never the app's 0–2.

`make ci` runs with the dev container's installed packages (the `backend-venv` volume). After pulling a `uv.lock` change, run `make sync` first so they match the lock file, as GitHub CI's `uv sync --frozen` does.

### Coverage

Coverage is configured in `backend/pyproject.toml`. `[tool.coverage.run]` sets `concurrency = ["greenlet", "thread"]`: SQLAlchemy's async engine runs ORM code inside greenlets, and coverage only traces those lines when it knows about greenlets. Without it, repository and service code reached through `AsyncSession` is under-reported.

### Dev stack configuration

`api`, `worker` and `beat` in `infra/docker-compose.dev.yml` share one service template, so all three load the same repo-root `.env` (`env_file`) and none repeats an environment list. All three validate it with the same `Settings` class (`backend/app/core/config.py`). The worker and beat exit at startup with a message naming every missing variable, e.g. `Missing required environment variable(s): OTP_HASH_SECRET`. Containers read `.env` only when they are created, so after editing `.env` run `make up` (which recreates changed containers); `docker compose restart` does not reload it.

The local equivalents of the `docker` and `security` jobs are optional:

```sh
docker build -t delivery-backend:local backend
trivy image --severity CRITICAL --ignore-unfixed --exit-code 1 delivery-backend:local
gitleaks git --redact .
```

## Workflows

### `.github/workflows/ci.yml`: every pull request and every push to `main`

A new push to a pull request cancels the run still in progress for it. Runs on `main` are never cancelled, because Render deploys only commits whose checks passed. Every job has a timeout (backend 45 min, mobile 30, others 15). The workflow token has `contents: read` only. `changes` also gets `pull-requests: read`, which it needs to list a PR's files.

| Job | Runs when | What it does |
| --- | --- | --- |
| `changes` | always | `dorny/paths-filter` sets `backend`, `web`, `mobile`, `infra` and `design` flags from the changed paths. A change to `ci.yml` itself sets every flag. |
| `backend` | `backend/` changed, or on `main` | Python 3.12 + uv (cached on `uv.lock`), with PostGIS 16-3.4 and Redis 7 service containers. Steps: `uv sync --frozen` → `ruff check` → `ruff format --check` → `mypy` → `alembic upgrade head` → `alembic check` (fails if models and migrations differ) → `alembic downgrade base` then `upgrade head` (every migration must be reversible) → `pytest` with coverage. Fails below 70% (`fail_under` in `backend/pyproject.toml`). Uploads `coverage.xml` and the HTML report as the `backend-coverage` artifact. |
| `docker` | `backend/` changed, or on `main` | Builds the runtime target of `backend/Dockerfile` with BuildKit and the GitHub Actions cache. Nothing is pushed. Trivy scans the image and fails on **CRITICAL** vulnerabilities that **have a fix**. |
| `design` | `design/` or `web/packages/api-client/openapi.json` (the icon keys) changed, or on `main` | Python 3.12, standard library only. Steps: `sha256sum --check` of the bundled fonts → `check_contrast.py` (every pair in `design/tokens/contrast-pairs.json` must meet WCAG 2.2 AA in both themes) → `build_tokens.py --check` (fails if the committed files in `design/tokens/build/` or the README color table are stale) → unit tests. See `design/README.md`. |
| `security` | always | gitleaks scans the **full git history** for secrets. `pip-audit` checks every package in `backend/uv.lock` (all groups, hash-checked) against known vulnerabilities. |
| `web` | `web/` changed, the API schema's sources (`backend/app/**`, `backend/uv.lock`) or the tokens and fonts `packages/ui` copies (`design/tokens/build/**`, `design/fonts/**`) changed, or on `main` | Node from `web/.nvmrc`, pnpm from `packageManager` in `web/package.json`, with the pnpm store cache (keyed on `pnpm-lock.yaml`) and the Turborepo local cache (`web/.turbo/cache`). Steps: `pnpm install --frozen-lockfile` → `pnpm lint` → `pnpm typecheck` → `pnpm test` → `pnpm build` (admin, customer-web, merchant-portal, with placeholder values for the build-time environment check) → Python 3.12 + uv, then `pnpm gen:api` and `git diff --exit-code`: fails if `web/packages/api-client` (`openapi.json`, `src/schema.d.ts`) differs from what the backend generates. The backend paths are in the filter so that a backend change that alters the schema fails here, not in a later web PR. See `web/README.md`. |
| `mobile` | `mobile` (incl. `design/tokens/build/**`, `design/fonts/**`, which bootstrap copies) | Flutter 3.47.8 with pub cache, `melos bootstrap` (copies tokens and fonts, generates l10n and freezed code), `melos run format:check`, `melos run analyze` (`--fatal-infos`), `melos run test`, and a debug APK of each app with `config/dev.json`. Before the builds it removes preinstalled SDKs the job does not use, and deletes each app's build output after its APK, because three builds otherwise fill the runner's disk. |

**Skipped jobs:** a job skipped by its `if:` shows as *Skipped*, and branch protection treats that as passing. So a docs-only PR does not wait for the backend job. `changes` is a required check too, so if the path filter itself breaks, the PR is still blocked.

### `.github/workflows/sast.yml`: SAST (Semgrep)

Runs Semgrep CE on every pull request, every push to `main`, and weekly (Monday 03:17 UTC, to pick up new registry rules). It uses the rulesets `p/python`, `p/security-audit`, `p/jwt`, `p/sql-injection`, `p/dockerfile`, `p/github-actions`, and for `web/` `p/javascript`, `p/typescript`, `p/react` and `p/nextjs`. It skips `tests/`, `alembic/versions/`, `*.test.ts`, `.next/` and the generated `web/packages/api-client/src/schema.d.ts`. Any finding fails the `sast (semgrep)` job and is printed in the log. The SARIF report is kept as the `semgrep-sarif` run artifact for 14 days.

Everything runs inside the job (pinned `semgrep/semgrep` image, metrics off), so it needs no GitHub Code Security licence and works on a private repo. It replaces the earlier CodeQL workflow; JavaScript and TypeScript are covered by the Semgrep rulesets above rather than by a CodeQL `javascript` language entry. Ruff's `S` rules already cover Bandit, so Bandit is not run separately.

To run it locally:

```sh
docker run --rm -v "$PWD:/src:ro" -w /src semgrep/semgrep:1.189.0 \
  semgrep scan --metrics=off --config p/python --config p/security-audit --config p/jwt \
  --config p/sql-injection --config p/dockerfile --config p/github-actions \
  --config p/javascript --config p/typescript --config p/react --config p/nextjs \
  --exclude '**/tests/**' --exclude '**/alembic/versions/**' --exclude '**/*.test.ts' \
  --exclude 'web/packages/api-client/src/schema.d.ts' --exclude '**/.next/**' --error
```

To silence a false positive, add `# nosemgrep: <rule-id>` on the line with a short reason.

### `.github/workflows/mobile-distribute.yml`: test builds for testers

Started by hand only (**Run workflow**). Builds signed release APKs of the chosen apps with `config/staging.json` plus the test server's URLs and Firebase settings from repository variables and secrets, and sends them to Firebase App Distribution. Secrets are passed only to the steps that use them. Setup: [DEPLOY_RENDER.md](DEPLOY_RENDER.md#6-mobile-apps-for-testers-firebase-app-distribution).

### `.github/dependabot.yml`

Weekly (Monday) updates for:

- backend Python packages (`uv` ecosystem, so `uv.lock` is updated as well as `pyproject.toml`),
- GitHub Actions (SHA pins and their version comments),
- the backend Dockerfile base image,
- Flutter packages (`pub`, `/mobile`),
- web packages (`npm`, `/web`: the pnpm workspace and `pnpm-lock.yaml`).

Minor and patch updates are grouped into one PR per ecosystem. Majors come one PR each, except for npm packages whose major is a deliberate, separate upgrade (TypeScript, Tailwind CSS, tailwind-merge, ESLint, `@types/node`), which are ignored: see the comments in `dependabot.yml`.

### Supply-chain rules

- Third-party actions are pinned to a full commit SHA with the version in a comment. Dependabot updates both. Never replace a pin with a tag.
- The gitleaks binary is downloaded at a fixed version and its SHA-256 is verified.
- pre-commit hook revisions are pinned to SHAs (`pre-commit autoupdate --freeze`).
- The Trivy action is pinned to v0.36.0, an immutable release published after the March 2026 tag compromise ([GHSA-69fq-xp46-6x23](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23)). The Trivy binary version is set explicitly.

## GitHub settings to enable by hand

The workflows cannot set these. An owner sets them once in the repository settings.

> Branch protection, and Environments with required reviewers, on a **private** repository need a paid plan (GitHub Pro or above for personal accounts). On the free plan these settings are unavailable or not enforced for private repos.

### 1. Branch protection for `main`

Settings → Branches → Add branch ruleset (or classic rule) targeting `main`:

- [x] Require a pull request before merging
- [x] Require status checks to pass, with these required checks:
  - `changes`
  - `backend`
  - `docker`
  - `security`
  - `design`
  - `mobile`
  - `web`

  A check appears in the search box only after it has run once, so open the PR that adds a job first.
- [x] Require branches to be up to date before merging
- [x] Block force pushes
- [x] Restrict deletions

### 2. Merge options

Settings → General → Pull Requests:

- [x] Allow squash merging (default message: *Pull request title and description*)
- [ ] Allow merge commits: off
- [ ] Allow rebase merging: off
- [x] Automatically delete head branches

### 3. Environments

Settings → Environments → New environment:

- **`staging`**: no protection rules for now.
- **`production`**: **Required reviewers** = the repository owner. Leave *Prevent self-review* off while the owner is the only maintainer. Optionally restrict deployment branches to `main`.

Deployment secrets go into these environments when deployment is added, never into the repo.

### 4. Security features (recommended)

Settings → Code security: enable Dependabot alerts, Dependabot security updates and secret scanning with push protection.
