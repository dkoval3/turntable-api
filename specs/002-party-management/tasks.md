# Tasks: Party Creation and Management

**Input**: Design documents from `/specs/002-party-management/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: Required, and written first. The [plan](plan.md#test-driven-development) has every test written and frozen before any behavior is built.

**Organization**: The plan's four stages decide the order. Phase 1 is the stubs, Phase 2 the tests, Phase 3 the freeze, and Phases 4 to 11 the implementation. Tests therefore sit in Phase 2 instead of inside each story, but they and the implementation are both labelled by story. Paths are relative to the `turntable-api` root.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: The user story the task belongs to. Tasks that serve several stories have no label

## Rules for every task

- Follow the layers in the [README](../../README.md#project-structure): routers → services → `domain/` and `models/`. Services never import FastAPI, and `domain/` imports no other layer.
- Every function has type hints, including tests and migrations. New folders get an `__init__.py`.
- Pass in the current time, settings and database sessions. Never look them up inside a service or `domain/`.
- Never read an email address for this feature, and never log a login cookie or the database address.
- Never run two copies of `pytest` at once, even for tasks marked [P], because each test empties the shared database.
- **From Phase 4 on, nothing in `tests/` may change**, except as [the plan allows](plan.md#changing-a-test-after-the-freeze). Report every such change to the owner in the plan's table.
- Commit only when the owner agrees.

---

## Phase 1: Stubs (Stage 1)

**Purpose**: Just enough for tests to import, pass the type checker and add rows. Functions marked "stub" raise `NotImplementedError`. See [research §17](research.md#17-stubs-for-test-first-development)

- [X] T001 Confirm the starting point, with `.venv` active and `docker compose up -d --wait` done: `alembic upgrade head`, `pytest` (131 tests), `mypy app tests migrations`, `ruff check` and `alembic check` all pass. If not, stop and tell the owner
- [X] T002 [P] Create `app/domain/validation.py` (real) by moving `Problem` and the display name check out of `app/domain/accounts.py`, renaming the check `clean_name`. Update the imports in `app/domain/accounts.py`, `app/services/accounts.py` and `app/cli.py`. Behavior and messages do not change
- [X] T003 [P] Add stub settings to `app/config.py`: `default_song_limit`, `default_time_window_minutes` and `live_check_seconds`, each an `int` with the default `-1` and no range
- [X] T004 [P] Create `app/domain/parties/__init__.py` and `app/domain/parties/standings.py`:
  - real: the type `Standing`, a `Literal` of `none`, `requested`, `rejected`, `invited`, `member` and `left`, and the type `StoredStanding`, which is the same without `none`
  - real: the errors `NotApprovedError` (joining without approval), `NoWaitingRequestError`, `LimitNotAllowedError` (setting a limit for someone not approved) and `AdminCannotLeaveError`
  - stubs, each taking the current `Standing`: `ask_to_join`, `join`, `leave` (also takes `is_admin`), `invite`, `approve` and `reject`, which return the new `Standing`, and `check_limit_allowed`, which returns nothing
- [X] T005 [P] Create `app/domain/song_limits.py` with the stub `song_limit(individual: int | None, default: int) -> int`
- [X] T006 Create `app/domain/parties/settings.py` (after T002):
  - real: the frozen dataclass `PartySettings` with `name: str | None`, `default_song_limit: int | None` and `time_window_minutes: int | None`, where `None` means left out
  - stubs: `check_settings(submitted: Mapping[str, object], *, name_required: bool) -> tuple[PartySettings, list[Problem]]` and `check_song_limit(submitted: Mapping[str, object]) -> tuple[int | None, list[Problem]]`
- [X] T007 Create `app/domain/parties/views.py`, and add the frozen dataclass `Person` (`id`, `username`, `display_name`, `is_admin`, and no email) to `app/domain/accounts.py` (after T002 and T004):
  - real, for input: `ActiveParty` (`id`, `name`, `default_song_limit`, `time_window_minutes`), `Participant` (a `Person`, their `standing` and `individual_song_limit`) and `PartyState` (`party: ActiveParty | None` and every `Participant`)
  - real, for output, with fields named and ordered as in [http-api.md](contracts/http-api.md#shared-formats): `Member`, `PartySummary`, `MemberParty(PartySummary)`, `AdminParty(MemberParty)`, `PartyResponse` (`party`, which may be `None`), `UserEntry` and `UserList` (`users`)
  - stubs: `party_view(state: PartyState, account_id: UUID) -> PartyResponse` and `user_list(state: PartyState) -> UserList`
- [X] T008 Create `app/models/parties.py` with `Party` and `Participation`, and import both in `app/models/__init__.py` (real, after T004). Follow [data-model.md](data-model.md) exactly:
  - `parties`: `id` uuid, primary key, server default `gen_random_uuid()`; `name` text, "Required. Stored without surrounding spaces"; `default_song_limit` and `time_window_minutes` integer, "Required. Copied from the settings if not chosen"; `started_at` timestamptz, "Required"; `ended_at` timestamptz, "Optional. Empty while the Party is active". Unique index `uq_parties_single_active` on `(ended_at IS NULL)` where `ended_at IS NULL`
  - `participations`: `id` as above; `party_id` "Required. References `parties`"; `account_id` "Required. References `accounts`"; `standing` stored as `Text` and typed `StoredStanding`, "Required. `requested`, `rejected`, `invited`, `member` or `left`"; `individual_song_limit` integer, "Optional. Whole number from 0 to 100. Empty means the Party's default applies". Unique `(party_id, account_id)`
- [X] T009 Create `migrations/versions/0002_create_party_tables.py` for both tables, with `down_revision` `0001` (real, after T008). Check that `alembic upgrade head`, `alembic downgrade 0001`, `alembic upgrade head` and `alembic check` all succeed
- [X] T010 [P] Create `app/changes.py`:
  - real: the constants `CHANNEL` (the notification channel) and `LISTENER_NAME` (the listening connection's `application_name`), and `Changes.__init__(database_url: str)`, which only stores the address
  - stubs: `announce(session: Session) -> None`; `Changes.listening()`, an async context manager that listens until it exits; `Changes.watch()`, a context manager that gives one live connection its `asyncio.Event`; and the property `Changes.watcher_count`
- [X] T011 Create `app/services/parties.py` (after T006 to T008):
  - real errors: `NoActivePartyError`, `PartyNotActiveError` (another Party is active), `PartyAlreadyActiveError`, `UserNotFoundError` and `InvalidSettingsError`, which holds a `list[Problem]`
  - stubs: `read_state(sessions) -> PartyState`; `start_party(sessions, admin_id, submitted, now, *, default_song_limit, default_time_window_minutes)`; `change_settings(sessions, party_id, submitted)`; `end_party(sessions, party_id, now)`; `ask_to_join`, `join` and `leave`, each `(sessions, party_id, account_id)`; `invite`, `approve`, `reject` and `remove_song_limit`, each `(sessions, party_id, account_id)`; and `set_song_limit(sessions, party_id, account_id, submitted)`
- [X] T012 Add the stub `list_people(session: Session) -> list[Person]` to `app/services/accounts.py` (after T007), and the stub `is_current(sessions, login_token, now, lifetime) -> bool` to `app/services/logins.py`. Do not call `announce` from sign-up or logout yet, or existing tests would fail
- [X] T013 Create `app/services/live.py` with the stub `live_events`, an async generator of `(event name, data)` (after T007 and T010). It takes the sessions, `Changes`, account ID, login token, a `Callable[[], datetime]` clock, the login lifetime and the check interval
- [X] T014 Update `app/routers/dependencies.py`:
  - real: a `get_clock` dependency returning a `Callable[[], datetime]`, because a stream needs the time repeatedly. `current_time` now calls the clock it is given, so replacing `get_clock` replaces both
  - stubs: `admin_account` (type `AdminAccount`) and `json_object_for_admin` (type `AdminJsonBody`)
- [X] T015 Create `app/routers/parties.py` with the 13 endpoints in [http-api.md](contracts/http-api.md) other than `GET /live`, and `app/routers/live.py` with `GET /live`. Each only raises `HTTPException(501)`, with **no login or admin check**, so that permission tests fail first. Include both routers in `app/main.py`. Do not start listening for changes
- [X] T016 Run `pytest`, `mypy app tests migrations`, `ruff check` and `alembic check`

**Checkpoint**: The existing 131 tests and all other checks pass, and the app behaves as before

---

## Phase 2: Tests (Stage 2)

**Purpose**: Every test for the feature, written from the spec and contracts and not from any planned code

**Rules for this phase**

- Each new test must fail because behavior is missing: a 501, a `NotImplementedError` or a wrong setting. Strengthen any that already pass.
- Each story adds its own rows with the helpers from T017, and never relies on another story's endpoints.
- A refused action checks both the status and that nothing changed in the database.
- Every wait has a time limit.
- Where a rule applies to many endpoints, use one parametrized case per endpoint, so that each story's cases can pass in turn.

### Test tools

- [X] T017 Update `tests/conftest.py`: set `default_song_limit=10`, `default_time_window_minutes=60` and `live_check_seconds=60` in the `settings` fixture (60 so that the regular check cannot hide a missing `announce`); replace `get_clock` instead of `current_time`; add `add_party` and `add_participation` to `Database`; and add a helper that returns a `TestClient` already logged in as an account
- [X] T018 Create `tests/routers/conftest.py` with the live updates helper (after T017):
  - It starts the app by entering one `TestClient` in a `with` block. Every other client that opens a stream on that app sets `client.portal` to the started client's `portal`, so that all streams run in the same event loop as the listener. Without this, each client gets its own loop and wake-ups do not work. (**Checked** on 2026-12-25 with 20 clients: the app starts once and every stream is cleaned up.)
  - It reads events in a background thread into a queue, asserts status 200 first so that a stub fails at once instead of hanging, and ignores comment lines
  - It offers "next event", "stream closed" and "disconnect", each with a time limit, and always stops its threads

### Shared parts

- [X] T019 [P] Extend `tests/test_config.py`, and add the three variables to `VARIABLES`: defaults 10, 60 and 15; ranges 0 to 100, 1 to 1,440 and 1 to 60. Test each end together with the value just outside it in one test, because accepting a valid value already works in the stub. The error names the setting
- [X] T020 [P] Create `tests/test_changes.py`, using `asyncio.run` and time limits:
  - an announced and committed change wakes every watcher on two separate `Changes` objects
  - an undone transaction sends nothing. Listen with a plain psycopg connection, undo one `announce`, commit another, and expect exactly one notification
  - after `pg_terminate_backend` on connections named `LISTENER_NAME` in the test database only, watchers are woken again, and later changes arrive
  - `watcher_count` returns to 0 when watchers close, including after an error
- [X] T021 [P] Create `tests/domain/__init__.py` and `tests/domain/test_song_limits.py`: no individual limit uses the default, an individual limit wins, an individual limit of 0 is not treated as empty, and a default of 0 works (FR-023)
- [X] T022 [P] Create `tests/domain/parties/__init__.py` and `tests/domain/parties/test_settings.py`, checking the exact messages in [http-api.md](contracts/http-api.md#bodies):
  - `name` 0, 1, 50 and 51 characters after trimming, only spaces, missing when required, `null`, not text, control characters and broken Unicode
  - each number at both ends and just outside, plus `true`, `"10"`, `10.0`, `10.5` and `null`. A missing `song_limit` is invalid
  - several problems are all listed, left-out fields are `None`, and unknown fields are ignored
- [X] T023 [P] Create `tests/domain/parties/test_standings.py`: one case for every cell of the [standings table](data-model.md#changes-of-standing), with the right error for each refusal, and the admin being unable to leave
- [X] T024 [P] Create `tests/domain/parties/test_views.py`: every cell of the FR-034 table for all six standings and the admin, comparing whole results so that an extra field fails. Also: no active Party; members sorted by username ignoring capitals, without those who are invited or left; own limit with and without an individual one, including 0; and `user_list` with and without a Party

### User stories

- [X] T025 [P] [US1] Create `tests/routers/parties/__init__.py` and `tests/routers/parties/test_start_end.py`:
  - US1.1 to US1.7. Starting with the limit, the window, both or neither (FR-001), and with invalid values
  - changed defaults affect only the next Party, including after a restart (FR-035). A restart is a second app from `make_app` on the same database
  - a restart keeps the members, invites, requests and settings
  - nothing carries over to the next Party (FR-006)
  - for each endpoint with a `party_id`: an ended Party's ID returns 409 with "There is no active Party", or "This Party is not active" while another is active, and changes nothing
- [X] T026 [P] [US2] Create `tests/routers/parties/test_join.py`: US2.1 to US2.7. Joining without approval returns 403 and creates no request. Asking when invited or left joins straight away. A member asking or joining again changes nothing. Approving or rejecting without a waiting request returns 409
- [X] T027 [P] [US3] Create `tests/routers/parties/test_invite.py`: US3.1 to US3.7. An unknown `account_id` returns 404. The list with no active Party has the standing `none` and `null` limits for everyone. Inviting someone who left changes nothing. The list is sorted by username, ignoring capitals
- [X] T028 [P] [US4] Create `tests/routers/parties/test_leave.py`: US4.1 to US4.4. Leaving twice, and leaving without being a member, return 200 and change nothing. Logging out does not end membership
- [X] T029 [P] [US5] Create `tests/routers/parties/test_settings.py`:
  - US5.1 to US5.8. Unreadable JSON and JSON that is not an object. Several problems at once, with nothing changed. Each invalid kind of value once per endpoint. An empty `PATCH` object changes nothing
  - individual limits for someone invited, a member, someone who left, and the admin. 409 for someone not approved, and 404 for an unknown user
  - removing a limit that is not set succeeds, and a limit survives leaving and rejoining (FR-017)
  - an invalid body returns 422 even if the Party has ended, following the contract's order of checks
- [X] T030 [US6] Create `tests/routers/test_live.py` (after T018). Prove "not sent" by following the hidden change with a visible one and comparing the next event exactly ([research §16](research.md#16-testing-live-updates)):
  - US6.1 to US6.7, and every row of [What causes an event](contracts/live-updates.md#what-causes-an-event), checking who receives it and who does not
  - on connecting, `party` and then, for the admin only, `users`. Each equals the matching `GET`
  - reconnecting gives the full current state (SC-007)
  - logging out closes the stream with nothing more sent. A lapsed login closes it within `live_check_seconds`, set to 1 in that test only. Opening a stream renews the login, but leaving it open does not (FR-028)
  - a change made through one app reaches a stream on another app with the same database. After the listening connection is cut, a change still arrives
  - 20 connections split between two apps: at least 95% of changes reach every connection allowed to see them within 2 seconds (SC-003)

### Across stories

- [X] T031 [P] Create `tests/routers/parties/test_permissions.py`, with one case per endpoint:
  - all 14 endpoints return 401 without a login, also with unreadable JSON or an invalid ID (FR-029)
  - every admin endpoint returns 403 for an ordinary user, both a member and not, also with an invalid body, and changes nothing (FR-030, SC-006)
  - success renews the login cookie. An invalid ID returns 422
  - no response or live event contains an email address (FR-031, SC-008). Check that each request succeeded, so that an error cannot pass
- [X] T032 [P] Create `tests/routers/parties/test_concurrency.py` with `all_at_once`:
  - 100 rounds of 10 simultaneous starts each start exactly one Party (SC-004)
  - ending against asking, joining and approving: either order is allowed, but once the Party has ended the other action gets 409 and changes nothing
  - approving against rejecting: one 204 and one 409, and the standing matches the winner
  - one user asking several times at once has one participation
- [X] T033 Run `mypy app tests migrations`, `ruff check` and `pytest`. Confirm that the existing 131 tests pass and that every new test fails for the right reason. Fix tests that fail for another reason, and strengthen new tests that pass

**Checkpoint**: Only the new tests fail, and only because behavior is missing

---

## Phase 3: Freeze (Stage 3)

**⚠️ CRITICAL**: No behavior may be built until the owner has agreed to the tests

- [X] T034 Check the tests in `tests/` against every acceptance scenario, edge case, requirement and success criterion in `specs/002-party-management/spec.md`, and against the plan's [table](plan.md#where-each-requirement-is-tested). Add anything missing, then repeat T033
- [ ] T035 Show the owner the list of tests and the failing run from `tests/`, and **stop until they agree**. Then commit the stubs and tests on their own, and record the commit's hash here as the freeze commit: `__________`

**Checkpoint**: The freeze commit exists

---

## Phase 4: Shared parts (Stage 4)

**Purpose**: What every story needs. No story can start until this is done

- [ ] T036 [P] Give the settings in `app/config.py` their real defaults and ranges: `DEFAULT_SONG_LIMIT` 10, "0 to 100"; `DEFAULT_TIME_WINDOW_MINUTES` 60, "1 to 1,440"; `LIVE_CHECK_SECONDS` 15, "1 to 60"
- [ ] T037 [P] Implement `app/domain/song_limits.py`, checking for `None` and not for a false value
- [ ] T038 [P] Implement `app/domain/parties/settings.py` with `clean_name`: "1 to 50 characters after removing surrounding spaces. No control characters or broken Unicode"; "Whole number from 0 to 100"; "Whole number from 1 to 1,440". Accept only `int`, and refuse `bool` explicitly. A present `null` is invalid
- [ ] T039 [P] Implement `app/domain/parties/standings.py` from the [standings table](data-model.md#changes-of-standing)
- [ ] T040 Implement `app/domain/parties/views.py`, using `song_limit` (after T037). Leave out fields a person may not see. Sort by lowercase username in Python, not Postgres
- [ ] T041 [P] Implement `app/changes.py`, following [research §3](research.md#3-how-a-change-reaches-the-connections):
  - `announce` sends an empty notification inside the caller's transaction
  - `Changes.listening` keeps one asynchronous psycopg connection with `autocommit`, the name `LISTENER_NAME` and short TCP keepalives. Convert SQLAlchemy's `postgresql+psycopg://` address to one psycopg accepts
  - it must not block or fail startup if Postgres is unavailable. If the connection is lost, log it without the address, try again every second, and wake every watcher once listening again
  - forget a watcher when its `watch` block ends
- [ ] T042 Implement reading the state (after T040): `list_people` in `app/services/accounts.py`, selecting only the ID, username, display name and admin flag, and `read_state` in `app/services/parties.py`, in one `REPEATABLE READ` transaction
- [ ] T043 Add private helpers to `app/services/parties.py` (after T042): one that locks the Party's row on condition that it has not ended, and raises `NoActivePartyError` or `PartyNotActiveError` otherwise; and one that finds the user (`UserNotFoundError` if missing) and their participation. Every action on an existing Party starts with the lock
- [ ] T044 Implement `admin_account` (403 for others) and `json_object_for_admin` in `app/routers/dependencies.py`. Check the login, then the admin, then the body. A body that cannot be read or is not an object returns 422 with `field` `null` and "Must be a JSON object"
- [ ] T045 Add the shared error responses to `app/routers/parties.py`, with the statuses and messages in [http-api.md](contracts/http-api.md#rules-for-every-endpoint), so that each endpoint does not repeat them
- [ ] T046 Run `mypy app tests migrations`, `ruff check` and `pytest`

**Checkpoint**: `tests/test_config.py`, `tests/test_changes.py`, everything in `tests/domain/` and the original 131 tests pass

---

## Phase 5: User Story 1 - Start and end a Party (Priority: P1) 🎯 MVP

**Goal**: The admin starts a Party that everyone can see, and ends it.

**Independent Test**: Start a Party as the admin, see its name as another user, end it, and start a new one.

- [ ] T047 [US1] Implement `start_party` and `end_party` in `app/services/parties.py`. Starting checks the settings, fills in the defaults it is given, adds the Party and makes the admin a `member`. Turn a conflict on `uq_parties_single_active` into `PartyAlreadyActiveError`. Ending sets only `ended_at`. Both call `announce` in the same transaction
- [ ] T048 [US1] Implement `GET /parties/active`, `POST /parties` (201) and `POST /parties/{party_id}/end` (204) in `app/routers/parties.py`. Describe the request body in the API docs by hand, as `app/routers/accounts.py` does

**Checkpoint**: `test_start_end.py` passes apart from the ended-Party cases for later endpoints, and any case that views people through `GET /users`, which US3 adds. The simultaneous starts, and the permission cases for these endpoints, pass

---

## Phase 6: User Story 2 - Ask to join a Party (Priority: P2)

**Goal**: A user asks to join, and the admin approves or rejects the request.

**Independent Test**: Ask as a user, approve as the admin, and see the user become a member. Repeat with a rejection.

- [ ] T049 [US2] Implement `ask_to_join`, `join`, `approve` and `reject` in `app/services/parties.py`: lock, find the participation, apply the function from `standings.py`, save, and call `announce` if anything changed
- [ ] T050 [US2] Implement `POST /parties/{party_id}/request` and `/join` (200, Party response), and `POST /parties/{party_id}/users/{account_id}/approve` and `/reject` (204) in `app/routers/parties.py`

**Checkpoint**: All of `test_concurrency.py` passes. `test_join.py` passes apart from any case that views requests through `GET /users`, which US3 adds

---

## Phase 7: User Story 3 - Invite friends (Priority: P3)

**Goal**: The admin picks people from a list of users, and they join when ready.

**Independent Test**: Invite a user, join as that user, and see them become a member with no further action by the admin.

- [ ] T051 [US3] Implement `invite` in `app/services/parties.py`, in the same way as T049
- [ ] T052 [US3] Implement `GET /users` and `POST /parties/{party_id}/users/{account_id}/invite` (204) in `app/routers/parties.py`

**Checkpoint**: `test_join.py` and `test_invite.py` pass

---

## Phase 8: User Story 4 - Leave and come back (Priority: P4)

**Goal**: A member leaves, and can rejoin without asking while the Party is active.

**Independent Test**: Leave as a member, confirm that the member list is gone, and rejoin without approval.

- [ ] T053 [US4] Implement `leave` in `app/services/parties.py`, keeping `individual_song_limit` (FR-017)
- [ ] T054 [US4] Implement `POST /parties/{party_id}/leave` (200, Party response) in `app/routers/parties.py`. The admin gets 409 and is told to end the Party instead

**Checkpoint**: `test_leave.py` passes

---

## Phase 9: User Story 5 - Configure the Party (Priority: P5)

**Goal**: The admin changes the name, the limits and the time window.

**Independent Test**: Change the name, window, default limit and one user's limit, and confirm that each member sees the right values.

- [ ] T055 [US5] Implement `change_settings`, `set_song_limit` and `remove_song_limit` in `app/services/parties.py`. Check the submitted values before locking the Party, so that 422 comes before 409. Save nothing if there is any problem
- [ ] T056 [US5] Implement `PATCH /parties/{party_id}` (200, Party response) and `PUT` and `DELETE /parties/{party_id}/users/{account_id}/song-limit` (204) in `app/routers/parties.py`, with the bodies described in the API docs

**Checkpoint**: Everything in `tests/routers/parties/` passes, apart from the stream's cases in `test_permissions.py`

---

## Phase 10: User Story 6 - See changes as they happen (Priority: P6)

**Goal**: Everyone connected is sent each change they may see.

**Independent Test**: Connect as the admin and a guest. Ask to join, approve and end the Party, and see each change reach the right connections.

- [ ] T057 [P] [US6] Implement `is_current` in `app/services/logins.py`, without renewing the login, and call `announce` when logging out ends a login
- [ ] T058 [P] [US6] Call `announce` when an account is created by sign-up in `app/services/accounts.py`
- [ ] T059 [US6] Implement `live_events` in `app/services/live.py` (after T057), following [research §4 and §5](research.md#4-the-live-updates-endpoint). Start watching before the first read, and then repeat:
  1. clear the flag, before reading
  2. read the state, then check the login, both with `asyncio.to_thread`. Stop if the login has ended
  3. send `party`, and for the admin `users`, if different from the last one sent on this connection
  4. wait for the flag, for at most the check interval, holding no database connection
- [ ] T060 [US6] Implement `GET /live` in `app/routers/live.py` with `EventSourceResponse` and `ServerSentEvent` from `fastapi.sse`. It requires and renews the login before the stream starts, and only turns what `live_events` gives into events
- [ ] T061 [US6] Create `Changes` in `app/main.py`, keep it on `app.state`, and listen for as long as the app runs, using a lifespan function

**Checkpoint**: Every test passes

---

## Phase 11: Finish

**Purpose**: Documentation and final checks

- [ ] T062 [P] Update `.env.example` with the three settings, their defaults and ranges
- [ ] T063 [P] Update `README.md`: what the API now covers, links to this feature's documents, the structure (including `changes.py`), the three settings with ranges, `--timeout-graceful-shutdown 5` in the run command with the reason, and the direct Postgres connection each server needs, which must not go through a transaction-mode pooler
- [ ] T064 Run `pytest`, `mypy app tests migrations`, `ruff check` and `alembic check`, and fix anything that fails in `app/` or `migrations/`
- [ ] T065 Carry out every step of the manual check in `specs/002-party-management/quickstart.md`, with two real servers. Correct the quickstart if it is wrong
- [ ] T066 Compare the result with `../turntable-spec/description.md`, the constitution, and every acceptance scenario in `specs/002-party-management/spec.md`. If anything differs, stop and ask the owner
- [ ] T067 Run `git diff <freeze commit> -- tests` with the hash from T035, and confirm that it matches the changes reported to the owner. If there were none, say so
- [ ] T068 Update the `turntable-api` row, the run command and any other affected commands in `../CLAUDE.md`

**Checkpoint**: The feature is done. Only now may the pull request be opened, because CI fails between the freeze and the end of Phase 10

---

## Dependencies

```text
Stubs → Tests → Freeze → Shared parts → US1 → US2 → US3 → US4 → US5 → US6 → Finish
```

- **Stubs**: T001 first. T002 → T006. T002 and T004 → T007. T004 → T008 → T009. T006 to T008 → T011. T007 → T012. T007 and T010 → T013. T015 needs only the existing app, and T016 is last.
- **Tests**: T017 → T018 → T030. T025 to T029, T031 and T032 need T017, and the event checks in T031 also need T018. T019 to T024 need only the stubs. T033 is last.
- **Freeze**: T034 → T035, which needs the owner.
- **Shared parts**: T037 → T040 → T042 → T043. T044 and T045 can follow the freeze directly. T046 is last.
- **Stories**: each needs only the shared parts to work, because its tests add their own rows. They edit the same two files, so do them in order. The exceptions are test cases that span stories, which each checkpoint names.
- **US6** comes last because its tests make changes through every other story's endpoints.
- **Finish**: T062 and T063 at any point after US6, then T064 to T068 in order.

## Parallel Opportunities

- **Stubs**: T002, T003, T004, T005 and T010
- **Tests**: T019 to T024 together. After T017 and T018, T025 to T029, T031 and T032 together. Write them in parallel, but run them one at a time
- **Shared parts**: T036, T037, T038, T039 and T041
- **US1 to US5**: none within a story, because the router needs the service
- **US6**: T057 and T058
- **Finish**: T062 and T063

```text
Example, the domain tests together:
T021 tests/domain/test_song_limits.py
T022 tests/domain/parties/test_settings.py
T023 tests/domain/parties/test_standings.py
T024 tests/domain/parties/test_views.py
```

## Implementation Strategy

1. **Phases 1 to 3**: stubs and tests, ending with the owner's agreement. Nothing works yet.
2. **MVP**: Phases 4 and 5. The admin can start and end a Party. Stop and check it before continuing.
3. **Add US2**: the first version with more than one person in a Party.
4. **Add US3 to US5**: invites, leaving and settings.
5. **Add US6**: live updates.
6. **Finish**: required before the feature counts as done.

After each story, its tests, all earlier tests and `mypy` must pass. The stories are points to check progress, not separate releases: the feature goes into one pull request at the end.
