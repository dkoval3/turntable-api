# Tasks: User Accounts

**Input**: Design documents from `/specs/001-user-accounts/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: Included, because the constitution requires automated tests, including for rejected requests. Within each story, write the tests first and see them fail.

**Organization**: Tasks are grouped by user story. Paths are relative to the `turntable-api` root.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: The user story the task belongs to

## Rules for every task

- Every function has type hints, including tests and migrations.
- Functions in `app/accounts.py` take the current time as an argument and never look it up. They open and finish their own database transaction.
- Never log, print or return a password, token or cookie value. The one exception is `create-token`, which prints the new token.

---

## Phase 1: Setup

**Purpose**: A project that installs, with a local database

- [X] T001 Confirm the prerequisites in `specs/001-user-accounts/quickstart.md`: `python3.14 --version` works and Docker is running. If either is missing, stop and ask the owner to install Python 3.14 (`brew install python@3.14`) or start Docker Desktop
- [X] T002 Create the virtual environment in `.venv` with `python3.14 -m venv .venv`, and confirm that `git status` does not list it. Use it for every later command
- [X] T003 Create `requirements.txt`: install the runtime packages at the exact versions in `plan.md` (using `psycopg[binary]`) into `.venv` with pip, then pin everything installed, including indirect packages, from `pip freeze`
- [X] T004 Create `requirements-dev.txt`: start with `-r requirements.txt`, then pin pytest 9.2.0, httpx2 2.18.1, mypy 2.5.0 and the packages they add. Do not add `httpx`, which `TestClient` has deprecated. Install it into `.venv` and confirm that `pip check` passes
- [X] T005 [P] Create `compose.yaml` with one `postgres:18.7` service: user, password and database all `turntable`, port `127.0.0.1:5432:5432`, a named volume mounted at `/var/lib/postgresql` (the location changed in version 18), and a `pg_isready` health check so that `docker compose up -d --wait` works
- [X] T006 [P] Create `.env.example` with `DATABASE_URL=postgresql+psycopg://turntable:turntable@localhost:5432/turntable`, `LOGIN_FAILURE_LIMIT=5`, `LOGIN_BLOCK_MINUTES=15`, `LOGIN_LIFETIME_DAYS=30` and `COOKIE_SECURE=false`, each with a short comment. Note that `COOKIE_SECURE` must be true anywhere except local development
- [X] T007 [P] Create `mypy.ini` with `strict = True`, `python_version = 3.14` and `plugins = pydantic.mypy`

**Checkpoint**: `pip check` passes and `docker compose up -d --wait` succeeds

---

## Phase 2: Foundational

**Purpose**: What every story needs. No story can start until this is done

- [X] T008 [P] Create `app/__init__.py` and `app/config.py` with a pydantic-settings `Settings` class read from the environment and `.env`: `DATABASE_URL` (required), `LOGIN_FAILURE_LIMIT` (default 5, "At least 1"), `LOGIN_BLOCK_MINUTES` (default 15, "At least 1"), `LOGIN_LIFETIME_DAYS` (default 30, "1 to 400") and `COOKIE_SECURE` (default true). Ignore unknown variables in `.env`
- [X] T009 [P] Create `app/db.py` with a function that builds an engine from a database URL with `hide_parameters=True`, and one that builds a `sessionmaker` from an engine. No global engine
- [X] T010 [P] Create `app/models.py` with the four tables in `data-model.md`: `accounts`, `account_creation_tokens`, `logins` and `login_failures`. Follow every type, "Required", "Optional", "unique" and default there. Each `id` is a `uuid` with the server default `gen_random_uuid()`; `login_failures` has `username_hash` as its primary key instead. All times are `timestamptz`. Give the unique indexes fixed names: `lower(username)`, `lower(email)`, and `is_admin` "where `is_admin` is true"
- [X] T011 Set up Alembic in `alembic.ini`, `migrations/env.py` and `migrations/script.py.mako`. `env.py` uses the models' metadata, and takes its database URL from `config.attributes` if a caller set one (for tests), otherwise from `Settings`. Do not put a URL in `alembic.ini`. The template must produce migrations with type hints
- [X] T012 Create the first migration in `migrations/versions/` for all four tables and their indexes. Check that `alembic upgrade head`, `alembic downgrade base` and `alembic check` (after upgrading again) all succeed
- [X] T013 [P] Create `app/security.py`:
  - hash and verify passwords with Argon2id (`memory_cost=19456`, `time_cost=2`, `parallelism=1`), with a fixed dummy hash for unknown usernames. Verifying a password with broken Unicode returns false instead of raising
  - generate account creation tokens (`secrets.token_hex(16)`) and login cookie values (`secrets.token_urlsafe(32)`)
  - hash text with SHA-256, accepting broken Unicode (`surrogatepass`)
- [X] T014 Create `app/main.py` with `create_app(settings: Settings | None = None) -> FastAPI`. It loads `Settings` if none is given, and keeps the settings and sessionmaker on `app.state`. Replace the `RequestValidationError` handler with one that returns 422 as `{"detail": [{"field", "message"}]}`, with `field` `null` if the JSON cannot be read, and never includes submitted values
- [X] T015 Create `tests/conftest.py`:
  - use a separate database named `turntable_test` on the same server as `DATABASE_URL`, created if missing. Refuse to run against any other name
  - run the real migrations once per test run, and empty all tables before each test
  - a controllable clock, an app built with `create_app`, and a factory for separate `TestClient`s (one per device) with base address `https://testserver`
  - helpers to add a token and an account directly to the database, so that each story can be tested alone
- [X] T016 [P] Create `tests/test_security.py`: a password verifies against its own hash and not another, broken Unicode does not raise, and generated tokens are 32 hexadecimal characters and differ. Create `tests/test_config.py`: defaults are right and out-of-range values are refused

**Checkpoint**: `pytest` and `mypy app tests migrations` pass

---

## Phase 3: User Story 1 - Create an account with a token (Priority: P1) 🎯 MVP

**Goal**: The owner issues a token, and a friend signs up with it and is logged in.

**Independent Test**: Run `create-token`, sign up with the token, and see the new account at `GET /api/v1/accounts/me`. Sign up with the same token again and get 401.

### Tests for User Story 1 (write first, and see them fail)

- [X] T017 [P] [US1] Create `tests/test_sign_up.py` for `POST /api/v1/accounts` and `GET /api/v1/accounts/me`, following `contracts/http-api.md`:
  - success returns 201 with exactly the four account fields, creates a non-admin account, uses the token, sets the cookie with every attribute in the contract, and `/accounts/me` then works
  - 401 with the same message for a token that is missing, not text, unknown or used, and for unreadable JSON or JSON that is not an object. The same 401 is returned when other details are also invalid or taken
  - 422 lists every invalid detail at once, including a taken username and email together. The token still works afterwards
  - limits: username 2, 3, 30 and 31 characters, and characters outside `A-Z a-z 0-9 _ -`; display name 0, 1, 50 and 51 characters after trimming; password 7, 8, 128 and 129 characters; invalid email; control characters in a display name; broken Unicode in a display name or password
  - usernames and emails differing only by capitals count as taken, and duplicate display names are allowed
  - a year-old token works, and spaces around a token are ignored
  - sending `is_admin: true` creates an ordinary account
  - `/accounts/me` without a cookie, or with an unknown one, returns 401
- [X] T018 [P] [US1] Create `tests/test_cli.py` with `create-token` tests, following `contracts/commands.md`: it prints only a token, the token works for sign-up, two runs give different tokens, and only the hash is stored
- [X] T019 [P] [US1] Create `tests/test_concurrency.py` with sign-up tests that use real threads and one client per thread: 100 rounds of 10 simultaneous sign-ups with one token each create exactly one account, with 401 for the other nine (SC-003). Two simultaneous sign-ups with different tokens and the same username create one account, and the loser gets 422 and can still use their token. Repeat with the same email

### Implementation for User Story 1

- [X] T020 [US1] Add shared validation to `app/accounts.py`, returning every problem as a field and message:
  - `username`: "3 to 30 characters, only `A-Z a-z 0-9 _ -`"
  - `email`: "Valid format, with no check that the domain exists. The part before the `@` must be unaccented". Use email-validator with `check_deliverability=False` and `allow_smtputf8=False`, and keep its normalized form
  - `display_name`: "1 to 50 characters after removing surrounding spaces. No control characters or broken Unicode". Reject Unicode categories `Cc` and `Cs` only, so that emoji still work
  - `password`: "8 to 128 characters. Not trimmed. No broken Unicode"
  - a missing or non-text value is a problem with that field
- [X] T021 [US1] Add token creation and sign-up to `app/accounts.py`, following `research.md` §4: lock the unused token with `FOR UPDATE`; validate the details and check for a taken username and email; hash the password; create the account and login; mark the token used; commit. On a unique index conflict, roll back and run once more from the start. Raise separate errors for an invalid token and for invalid details
- [X] T022 [US1] Add the login check to `app/accounts.py`: one `UPDATE ... RETURNING` that matches the cookie's hash only while `last_used_at` is less than `LOGIN_LIFETIME_DAYS` ago, sets `last_used_at` to now, and returns the account
- [X] T023 [US1] Create `app/routes.py` with a router under `/api/v1`, and include it in `app/main.py`:
  - a replaceable dependency for the current time, used by `tests/conftest.py`
  - one function that sets the `turntable_login` cookie with the attributes in `contracts/http-api.md`, with `Max-Age` from `LOGIN_LIFETIME_DAYS` and `Secure` from `COOKIE_SECURE`
  - a "who is logged in" dependency that returns 401 without a current login and renews the cookie
  - `POST /accounts`, which reads the raw JSON itself so that the token is checked before anything else (`research.md` §5). Run the database work in the thread pool, and describe the request body in the API docs by hand
  - `GET /accounts/me`
- [X] T024 [US1] Create `app/cli.py` with argparse and the `create-token` command, run as `python -m app.cli create-token`. Put the work in a `main(argv)` function that loads `Settings` when called, so that tests can point it at the test database

**Checkpoint**: The T017 to T019 tests and mypy pass. Friends can create accounts

---

## Phase 4: User Story 2 - Log in (Priority: P2)

**Goal**: A person logs in from any device and stays logged in between Parties. Password guessing is limited.

**Independent Test**: With an account added directly to the database, log in, view the account, and confirm that wrong credentials are rejected and then blocked.

### Tests for User Story 2 (write first, and see them fail)

- [ ] T025 [P] [US2] Create `tests/test_login.py` for `POST /api/v1/login`, following `contracts/http-api.md`:
  - success returns 200 with the account and cookie, with any capitals in the username
  - a wrong password and an unknown username return identical 401 responses
  - a missing or non-text field returns 422, does not count as a failure, and does not repeat the submitted password
  - broken Unicode in the username or password returns 401
  - two devices can be logged in at once
  - a login last used 29 days ago works and restarts the 30 days. One last used exactly 30 days ago, or longer, returns 401. A changed `LOGIN_LIFETIME_DAYS` is respected by both the check and the cookie
  - the 5th wrong password returns 401, and the next attempt returns 429 even with the right password, with `Retry-After` in seconds
  - after 15 minutes the right password works, and counting starts again from zero. Attempts during a block do not extend it
  - 4 failures and then a success return the count to zero
  - an unknown username is blocked in the same way, and capitals do not avoid the limit
  - a block does not affect a device that is already logged in, or other usernames
  - changed `LOGIN_FAILURE_LIMIT` and `LOGIN_BLOCK_MINUTES` are respected
  - a successful login deletes that account's lapsed logins, and no others
- [ ] T026 [P] [US2] Add to `tests/test_concurrency.py`: 20 simultaneous wrong passwords for one username return exactly five 401s and fifteen 429s, both for an existing username and for an unknown one with no row yet

### Implementation for User Story 2

- [ ] T027 [US2] Add login to `app/accounts.py`, following `research.md` §8: insert the `login_failures` row if missing, keyed by the SHA-256 hash of the lowercase username, and lock it; refuse if blocked, with the seconds left; verify the password while holding the lock, using the dummy hash for an unknown username. On failure, add 1, and at the limit set `blocked_until` and return the count to 0. **Commit before raising the error**, or the failure is lost. On success, return the count to 0, delete the account's lapsed logins, and create the login
- [ ] T028 [US2] Add `POST /login` to `app/routes.py`, returning 200, 401, 422 or 429 as in `contracts/http-api.md`

**Checkpoint**: The T025 and T026 tests pass, and all earlier tests still pass

---

## Phase 5: User Story 3 - Log out (Priority: P3)

**Goal**: A person logs out on the device they are using, and only there.

**Independent Test**: With one account logged in on two devices (added directly to the database), log out on one and confirm that only that one loses access.

### Tests for User Story 3 (write first, and see them fail)

- [ ] T029 [P] [US3] Create `tests/test_logout.py` for `POST /api/v1/logout`: it returns 204 and clears the cookie; a kept copy of the old cookie gets 401 on the very next request; another device stays logged in; logging out twice, without a cookie, or after the login has lapsed still returns 204

### Implementation for User Story 3

- [ ] T030 [US3] Add logout to `app/accounts.py`, deleting the login that matches the cookie's hash, if any
- [ ] T031 [US3] Add `POST /logout` to `app/routes.py`. It does not use the "who is logged in" dependency, so it never returns 401 or renews the cookie. Clear the cookie with the same attributes it was set with

**Checkpoint**: The T029 tests pass, and all earlier tests still pass

---

## Phase 6: User Story 4 - Set up the admin account (Priority: P4)

**Goal**: The owner creates the one admin account with a command.

**Independent Test**: Run `create-admin` with no admin, and confirm that the stored account is the admin. Run it again and confirm that it refuses.

### Tests for User Story 4 (write first, and see them fail)

- [ ] T032 [P] [US4] Add `create-admin` tests to `tests/test_cli.py`, following `contracts/commands.md`: it creates an admin whose stored password hash verifies; a second run refuses before asking anything, exits with 1 and changes nothing; invalid details, a taken username or email, and passwords that differ are listed, with exit code 1 and no changes; the password is never printed
- [ ] T033 [P] [US4] Add to `tests/test_concurrency.py`: creating two admins at the same moment creates exactly one, and the other is refused with a clear error

### Implementation for User Story 4

- [ ] T034 [US4] Add admin creation to `app/accounts.py`, with the same validation as sign-up and no token. Turn a conflict on the admin index into an "admin already exists" error, and a conflict on username or email into the usual "taken" problem
- [ ] T035 [US4] Add `create-admin` to `app/cli.py`. Check for an existing admin first, then ask for username, email, display name and password, with the password hidden (`getpass`) and entered twice. Do not accept any of these as arguments

**Checkpoint**: The T032 and T033 tests pass, and all earlier tests still pass

---

## Phase 7: Polish

**Purpose**: Checks across all stories, and documentation

- [ ] T036 [P] Create `tests/test_privacy.py`: run sign-up, login, failed login, block, logout, both commands and a forced database error with all logging captured at debug level. Confirm that no password, token, cookie value or password hash appears in any log, error response or response body, and that only `/accounts`, `/login` and `/accounts/me` return an email address (SC-008, FR-030)
- [ ] T037 [P] Create `README.md`: what the API is, setup, how to run it, the tests and the type check, the two commands, and the settings. Link to `specs/` for details
- [ ] T038 Run `pytest` and `mypy app tests migrations`, and fix anything that fails in `app/`, `tests/` or `migrations/`
- [ ] T039 Carry out every step of the manual check in `specs/001-user-accounts/quickstart.md` against a real server, including the block expiring. Correct the quickstart if it is wrong
- [ ] T040 Compare the result with `../turntable-spec/description.md` and every acceptance scenario in `specs/001-user-accounts/spec.md`. If anything differs, stop and ask the owner
- [ ] T041 Update the `turntable-api` row and the Commands section in `../CLAUDE.md`

---

## Dependencies

```text
Setup → Foundational → US1 → US2 → US3 → US4 → Polish
```

- **Setup**: T001 → T002 → T003 → T004. T005 to T007 can be done at any point in the phase.
- **Foundational**: T010 → T011 → T012 → T015. T014 needs T008 and T009. T015 also needs T014. T016 needs T008 and T013.
- **US1** creates `app/accounts.py`, `app/routes.py` and the cookie handling. US2 and US3 add to them, so US1 comes first.
- **US2, US3 and US4** do not need each other, and their tests add accounts directly to the database. They edit the same files, so do them in order.
- **Within each story**: tests, then `app/accounts.py`, then `app/routes.py` or `app/cli.py`.

## Parallel Opportunities

- **Setup**: T005, T006 and T007
- **Foundational**: T008, T009, T010 and T013
- **US1 tests**: T017, T018 and T019
- **US2 tests**: T025 and T026
- **US4 tests**: T032 and T033
- **Polish**: T036 and T037

```text
Example, User Story 1 tests together:
T017 tests/test_sign_up.py
T018 tests/test_cli.py
T019 tests/test_concurrency.py
```

## Implementation Strategy

1. **MVP**: Phases 1 to 3. You can issue tokens, and friends can create accounts. Stop and check it before continuing.
2. **Add US2**: people can log in on other devices, and return after a login lapses. This is the first version worth giving to friends.
3. **Add US3 and US4**: logging out, and the admin account that the Parties feature will need.
4. **Polish**: required before the feature counts as done.

Commit after each task or small group, once the owner has agreed to commits.
