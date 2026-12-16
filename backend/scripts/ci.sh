#!/bin/sh
# Backend CI checks, the same steps as the `backend` job in
# .github/workflows/ci.yml. Keep the two in step.
#
# Run it with `make ci` from the repo root: that runs it inside the running dev
# api container with CI_USE_TEST_DATABASE=1, which first switches DATABASE_URL
# to the separate `<db>_test` database and recreates it empty, because the
# alembic downgrade step drops every table. Without that variable it uses
# DATABASE_URL as given (GitHub CI's throwaway service database). Never point
# DATABASE_URL at a database whose data you want to keep.
set -eu

step() { printf '\n==> %s\n' "$1"; }

if [ "${CI_USE_TEST_DATABASE:-0}" = 1 ]; then
  step "use the throwaway test database (<db>_test), recreated empty"
  DATABASE_URL=$(python -c 'from tests.database import use_test_database; print(use_test_database())')
  export DATABASE_URL
  python -c 'import asyncio, os; from tests.database import create_test_database; asyncio.run(create_test_database(os.environ["DATABASE_URL"]))'
fi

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
