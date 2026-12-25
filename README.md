# Turntable API

The common REST API for Turntable, a group listening app for Spotify that keeps the shared queue fair. The web app and iOS client both use it. It is written in Python with FastAPI and stores its data in Postgres.

So far it covers user accounts: signing up with a single-use token, logging in and out, and creating the one admin account.

Each feature's design is in [`specs/`](specs/). For user accounts, start with the [spec](specs/001-user-accounts/spec.md), the [HTTP API](specs/001-user-accounts/contracts/http-api.md) and the [quickstart](specs/001-user-accounts/quickstart.md), which includes a manual check.

## Project structure

Code is grouped by layer, then by feature. Parties, the queue and Spotify are not built yet, and show where new code goes:

```text
app/
├── main.py       # creates the app and includes the routers
├── cli.py        # server commands
├── config.py     # settings
├── db.py         # database connection
├── security.py   # password hashing and random tokens
├── routers/      # HTTP endpoints: accounts.py, logins.py, parties.py, queue.py
├── services/     # use cases and transactions: accounts.py, logins.py, parties.py, queue.py
├── domain/       # pure rules, such as queue order and song limits: accounts.py, queue.py
├── models/       # database tables: accounts.py, parties.py, queue.py
└── clients/      # calls to other systems: spotify.py

tests/
├── conftest.py   # shared fixtures and helpers
├── test_cli.py   # as in app/, tests of top-level modules or the whole app stay here
├── routers/      # tests through the HTTP API: test_login.py, test_parties.py
├── services/     # tests that call services directly
├── domain/       # tests of pure rules, without a database
└── clients/      # tests against fake responses, never the real Spotify API
```

**Separation of concerns and loose coupling are priorities.** When choosing where code goes, prefer the option that keeps them:

- **Separation of concerns:** each module has one clear purpose. If describing it takes an "and", consider splitting it.
- **Loose coupling:** a module relies only on what another one offers publicly, never on its private helpers or how it works inside. Features use each other through their services, and do not change each other's tables directly.
- **One direction:** routers call services, and services use `domain/`, `models/` and `clients/`. Nothing imports back the other way, and there are no circular imports.
- **Replaceable dependencies:** pass in the current time, settings, database sessions and the Spotify client instead of creating them where they are used, so that tests can replace them.

In practice:

- Routers handle HTTP only: they read the request, call a service, and turn its result or error into a response.
- Endpoints get shared values, such as the current time and the logged-in account, from `routers/dependencies.py`.
- Every table is imported in `models/__init__.py`, so that Alembic finds it.
- Services do not import from routers or FastAPI, so that server commands and background work can use them too.
- `domain/` does not import from other layers, FastAPI or SQLAlchemy. It takes the current time as an input.
- Only `clients/spotify.py` calls Spotify.
- A feature usually starts with one module in each layer it needs. Split a module when it covers separate concerns or becomes hard to follow, naming each part for what it does, such as `domain/round_robin.py` and `domain/song_limits.py`. If a feature has several modules in one layer, they can go in a subfolder, such as `domain/queue/`.
- Create a folder when it gets its first module, with an `__init__.py`, in both `app/` and `tests/`.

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
| `LOGIN_FAILURE_LIMIT` | 5 | Failed logins in a row before a username is blocked (1 or more) |
| `LOGIN_BLOCK_MINUTES` | 15 | How many minutes a block lasts (1 or more) |
| `LOGIN_LIFETIME_DAYS` | 30 | How many days a device stays logged in without being used (1 to 400) |
| `COOKIE_SECURE` | true | Set to false only for local development over plain HTTP |
