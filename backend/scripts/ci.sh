#!/bin/sh
# Backend CI checks, the same steps as the `backend` job in
# .github/workflows/ci.yml. Keep the two in step.
#
# Run it with `make ci` from the repo root: that starts a throwaway database
# (infra/docker-compose.ci.yml), because the alembic downgrade step drops every
# table. Never point DATABASE_URL at a database whose data you want to keep.
set -eu

step() { printf '\n==> %s\n' "$1"; }

step "ruff check"
ruff check .
step "ruff format --check"
ruff format --check .
step "mypy"
mypy
step "alembic upgrade head"
alembic upgrade head
step "alembic check (models match migrations)"
alembic check
step "alembic downgrade base, upgrade head (reversibility)"
alembic downgrade base
alembic upgrade head
step "pytest with coverage (fails under fail_under in pyproject.toml)"
pytest --cov --cov-report=term-missing --cov-report=xml:coverage.xml --cov-report=html:htmlcov

printf '\nAll backend CI checks passed.\n'
