# Implementation Plan: User Accounts

**Branch**: `001-user-accounts` (not created yet, as `turntable-api` is not a git repository) | **Date**: 2026-12-19 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-user-accounts/spec.md`

## Summary

People sign up with a single-use token, log in with a username and password, and log out per device. The owner issues tokens and creates the one admin account with server commands.

This is the first code in `turntable-api`, so it also sets up the project. It is a small FastAPI app on Postgres. Each login is a random value kept in an HttpOnly cookie, and Postgres stores only its hash. Database row locks and unique indexes enforce single-use tokens, the failed login limit and the single admin, so simultaneous requests cannot get around them.

## Technical Context

**Language/Version**: Python 3.14

**Primary Dependencies**: FastAPI 0.168.3, Uvicorn 0.58.0, SQLAlchemy 2.1.10, Alembic 1.20.1, psycopg 3.3.10, argon2-cffi 25.1.0, pydantic-settings 2.16.4, email-validator 2.4.0

**Storage**: PostgreSQL 18, run locally with Docker Compose

**Testing**: pytest 9.2.0 and FastAPI's `TestClient` (with httpx2 2.18.1), against a real Postgres database. mypy 2.5.0 in strict mode checks types

**Target Platform**: Linux server on AWS, at `turntable.danekoval.com/api/v1`; developed on macOS

**Project Type**: Web service with a small command-line tool

**Performance Goals**: Sign-up, login and logout feel instant to a person. No throughput target is needed at this scale

**Constraints**: One server process is enough. The server must use HTTPS anywhere except local development, because the login cookie is marked `Secure`

**Scale/Scope**: One group of friends (tens of accounts); 4 endpoints, 2 commands, 4 tables

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Rule | Status | How this plan meets it |
|---|---|---|
| I. The App Owns the Queue | Not applicable | No queue in this feature |
| II. Queue Rules Are Tested First | Not applicable | No queue logic. The current time is still passed in, so the 30-day and 15-minute rules can be tested without waiting |
| III. The API Enforces Every Rule | Pass | Every rule is enforced in the API or the database. Web and iOS use the same endpoints and the same cookie |
| IV. Spotify Is an Unreliable, Limited Dependency | Not applicable | No Spotify calls |
| V. Build Only the MVP | Pass | Traces to Account Management in `description.md`. One admin only. Nothing from the spec's "Not included" list is added |
| Technology | Pass | Python, FastAPI, Postgres and REST. pip with a virtual environment, and exact versions in requirements files |
| Technology: type hints | Pass | All functions have type hints, and mypy must pass in strict mode ([research §13](research.md#13-type-checking)) |
| Technology: UUIDs as IDs | Pass | Accounts, tokens and logins use version 4 UUIDs. `login_failures` is a counter, not an entity, and is keyed by username hash ([research §12](research.md#12-ids)) |
| Security: secrets not committed, logged or sent | Pass | `.env` is git-ignored. Tokens and logins are stored as hashes. Validation errors never repeat submitted values ([research §6](research.md#6-validation-errors)) |
| Security: password hashing | Pass | Argon2id |
| Security: single-use tokens under a race | Pass | Row lock on the token ([research §4](research.md#4-single-use-tokens)), tested with simultaneous requests |
| Workflow: tests cover permissions and rejections | Pass | Each acceptance scenario and edge case becomes a test |

**After Phase 1 design**: checked again, with no violations. Rechecked against constitution 1.1.0, which added the UUID and type hint rules.

## Project Structure

### Documentation (this feature)

```text
specs/001-user-accounts/
├── spec.md
├── plan.md              # This file
├── research.md          # Decisions and reasons
├── data-model.md        # Tables and rules
├── quickstart.md        # How to run and check the feature
├── contracts/
│   ├── http-api.md      # Endpoints
│   └── commands.md      # Server commands
├── checklists/
│   └── requirements.md
└── tasks.md             # Created by /speckit-tasks
```

### Source Code (repository root)

```text
app/
├── main.py              # Creates the app; validation error handler
├── config.py            # Settings from environment variables
├── db.py                # Database connection and transactions
├── models.py            # The four tables
├── security.py          # Password hashing; random tokens and their hashes
├── accounts.py          # Account, token and login rules; takes the current time as input
├── routes.py            # The four endpoints (under `/api/v1`), cookie handling, "who is logged in" check
└── cli.py               # create-token and create-admin

migrations/              # Alembic
└── versions/

tests/
├── conftest.py          # Test database, controllable clock, client
├── test_sign_up.py
├── test_login.py
├── test_logout.py
├── test_cli.py
├── test_concurrency.py  # Simultaneous sign-ups and wrong guesses
└── test_privacy.py      # Nothing secret in logs or responses

.env.example
.gitignore               # Includes .env (secrets) and .venv/ (virtual environment)
alembic.ini
compose.yaml             # Local Postgres
mypy.ini                 # Strict mode, with the Pydantic plugin
requirements.txt         # Everything the server needs, exact versions
requirements-dev.txt     # requirements.txt plus test packages and mypy
README.md                # Setup and commands
```

**Structure Decision**: One flat `app/` package. `accounts.py` holds the rules, and both the endpoints and the commands call it. There are no further layers, because the feature has only four tables. Later features can add modules beside these.

## Complexity Tracking

No constitution violations to justify.
