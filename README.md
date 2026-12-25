# Turntable API

The common REST API for Turntable, a group listening app for Spotify that keeps the shared queue fair. The web app and iOS client both use it. It is written in Python with FastAPI and stores its data in Postgres.

So far it covers user accounts: signing up with a single-use token, logging in and out, and creating the one admin account.

Each feature's design is in [`specs/`](specs/). For user accounts, start with the [spec](specs/001-user-accounts/spec.md), the [HTTP API](specs/001-user-accounts/contracts/http-api.md) and the [quickstart](specs/001-user-accounts/quickstart.md), which includes a manual check.

## Setup

You need Python 3.14 and Docker Desktop, running.

```bash
python3.14 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
docker compose up -d --wait
alembic upgrade head
```

If creating the virtual environment fails, see the note in the [quickstart](specs/001-user-accounts/quickstart.md#setup).

Run the commands below from this folder with the virtual environment active.

## Run

```bash
uvicorn app.main:create_app --factory --reload
```

The API is then at `http://localhost:8000/api/v1`, with interactive docs at `http://localhost:8000/docs`.

## Test

```bash
pytest
mypy app tests migrations
ruff check              # add --fix to apply the safe fixes
alembic check           # finds model changes that have no migration
```

The tests need Postgres running. They create and use their own database, `turntable_test`, and leave your local data alone. Do not run two copies of the tests at once, because each test empties that database.

`alembic check` compares the models with your local database, so run `alembic upgrade head` first.

GitHub runs all four checks on every pull request and every push to `main` (see [`ci.yml`](.github/workflows/ci.yml)). To run them on a branch without a pull request, use **Run workflow** on the Actions tab, or `gh workflow run ci.yml --ref <branch>`.

## Server commands

```bash
python -m app.cli create-token   # issue a single-use account creation token
python -m app.cli create-admin   # create the one admin account
```

`create-token` prints a token to send to one person. It cannot be shown again. `create-admin` asks for the details, and refuses if an admin already exists. See the [commands contract](specs/001-user-accounts/contracts/commands.md).

## Settings

Read from environment variables, or from `.env`.

| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | none, required | The Postgres database |
| `LOGIN_FAILURE_LIMIT` | 5 | Failed logins in a row before a username is blocked |
| `LOGIN_BLOCK_MINUTES` | 15 | How long a block lasts |
| `LOGIN_LIFETIME_DAYS` | 30 | How long a device stays logged in without being used (1 to 400) |
| `COOKIE_SECURE` | true | Set to false only for local development over plain HTTP |
