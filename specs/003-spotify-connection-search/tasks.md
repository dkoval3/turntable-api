# Tasks: Spotify Connection and Song Search

**Input**: Design documents from `/specs/003-spotify-connection-search/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/http-api.md](contracts/http-api.md), [quickstart.md](quickstart.md)

**Tests**: Required, and written first, with the four stages of [feature 002](../002-party-management/plan.md#test-driven-development): stubs, tests, freeze, implementation.

**Organization**: Part A (User Story 1) and Part B (User Stories 2 and 3) each go through all four stages and end in their own pull request. Tests therefore sit in one phase per part, labelled by story. Paths are relative to the `turntable-api` root.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: The user story the task belongs to. Tasks that serve several stories have no label

## Rules for every task

- Follow the layers in the [README](../../README.md#project-structure). Services never import FastAPI, and `domain/` imports no other layer.
- Every function has type hints, including tests and migrations. New folders get an `__init__.py`.
- Pass in the current time, settings, sessions, search storage and the Spotify client. Never create them where they are used.
- Tests never call the real Spotify API, and never contain real credentials. Never print or log `.env`.
- Never run two copies of `pytest` at once, even for tasks marked [P], because each test empties the shared database.
- **After a part's freeze, nothing in `tests/` may change**, except as [feature 002 allows](../002-party-management/plan.md#changing-a-test-after-the-freeze). Report every such change to the owner in that plan's table.
- Commit only when the owner agrees.
- "All checks" means `pytest`, `mypy app tests migrations`, `ruff check` and `alembic check`.

---

# Part A: Search

## Phase 1: Setup and stubs

**Purpose**: Just enough for tests to import, pass the type checker and add rows. Functions marked "stub" raise `NotImplementedError`

- [X] T001 Confirm the starting point, with `.venv` active, `docker compose up -d --wait` done and `alembic upgrade head` run: all checks pass. Note the number of tests in `tests/`. If anything fails, stop and tell the owner
- [X] T002 [P] Move `httpx2==2.18.1`, `httpcore2==2.18.1` and `truststore==0.10.5` from `requirements-dev.txt` to `requirements.txt`
- [X] T003 [P] Add stub settings to `app/config.py`: `spotify_client_id` and `spotify_client_secret` (`str`, default empty, the secret with `repr=False`), `spotify_country` (`str`, default empty), and `search_limit_per_minute` and `search_reuse_minutes` (`int`, default `-1`, no range). Add made-up `SPOTIFY_CLIENT_ID` and `SPOTIFY_CLIENT_SECRET` values to `env` in `.github/workflows/ci.yml`, with a comment that they are not secrets
- [X] T004 [P] Create `app/domain/songs.py`:
  - real: the frozen dataclasses `Artwork`, `Song` and `SongPage` (`songs`, `next_page: int | None`), with fields named and ordered as in the [contract](contracts/http-api.md#search). An artwork's width and height may be `None`
  - stub: `clean_search_text(text: str) -> str`, which raises `ValueError` with the message to show
- [X] T005 [P] Create `app/domain/search_limit.py` with two stubs: `recent(searches: Sequence[datetime], now: datetime) -> list[datetime]` and `seconds_to_wait(searches: Sequence[datetime], now: datetime, limit: int) -> int | None`
- [X] T006 Create `app/models/search.py` with `SavedSearch`, `RecentSearches` and `SpotifyPause`, import them in `app/models/__init__.py`, and create `migrations/versions/0003_create_search_tables.py` (real). Follow the [data model](data-model.md#part-a-search):
  - `saved_searches`: `search_text` text, "Primary key with `page`. Trimmed and in lower case"; `page` integer, "1 to 100"; `results` jsonb; `saved_at` timestamptz. All required
  - `recent_searches`: `account_id` uuid, "Primary key. References `accounts`"; `searched_at` timestamptz[], required
  - `spotify_pauses`: `endpoints` text, "Primary key. Only `search` for now"; `paused_until` timestamptz, required
  - check that `alembic upgrade head`, `alembic downgrade 0002`, `alembic upgrade head` and `alembic check` all succeed
- [X] T007 Create `app/clients/__init__.py` and `app/clients/spotify.py` (after T004):
  - real errors: `SpotifyUnavailableError`, and `SpotifyLimitedError` with `retry_after: int | None` in seconds
  - stub: the class `SpotifyClient`, given the client ID, secret, country and an optional `httpx2` transport for tests, with `search(text: str, page: int, now: datetime) -> SongPage`. Its constructor is real and sends nothing
- [X] T008 Create `app/services/search_storage.py` (after T004 and T006):
  - real: the abstract class `SearchStorage` (`ABC`), with the five methods in the [data model](data-model.md#search-storage) as `@abstractmethod`
  - stub: `PostgresSearchStorage(SearchStorage)`, given the sessions
- [X] T009 Add stubs to `app/services/parties.py` and a new `app/services/search.py` (after T007 and T008):
  - `app/services/parties.py`: `check_member(sessions, party_id, account_id) -> None`, and the real error `NotAMemberError`
  - `app/services/search.py`: `search_songs(storage, spotify, account_id, text, page, now, *, limit, lifetime) -> SongPage`, and the real errors `SearchLimitError(seconds_left: int)` and `SearchUnavailableError(seconds_left: int | None)`
- [X] T010 Create `app/routers/search.py` with `GET /parties/{party_id}/song-search`, which only raises `HTTPException(501)` and does **not** check the login. In `app/main.py`, include it and create the `SpotifyClient` and `PostgresSearchStorage` in `app.state`. In `app/routers/dependencies.py`, add `get_spotify` and `get_search_storage` (real, after T007 and T008)
- [X] T011 Run all checks. The tests counted in T001 still pass in `tests/`

**Checkpoint**: The app behaves as before

---

## Phase 2: Tests and freeze

**Purpose**: Every test for Part A, written from the spec and contract and not from any planned code. Each must fail because behavior is missing. A refused action checks both the status and that Spotify was not asked

- [X] T012 Update `tests/conftest.py`:
  - put made-up values for the required Spotify settings in the environment before `Settings()` is first used, and in the `settings` fixture together with `spotify_country="US"`, `search_limit_per_minute=30` and `search_reuse_minutes=10`
  - add `FakeSpotify`, which records each search and returns prepared pages or raises a prepared error. `make_app` replaces `get_spotify` with one fake shared by every app in the test, so that two apps act as two servers
- [X] T013 [P] Extend `tests/test_config.py`:
  - defaults `US`, 30 and 10. `SEARCH_LIMIT_PER_MINUTE` "1 to 1,000" and `SEARCH_REUSE_MINUTES` "1 to 60", at both ends and just outside
  - a missing or blank client ID or secret is refused, and so is a country that is not two capital letters
  - `repr` hides the secret. Existing tests that build `Settings()` get the required values from the `no_local_settings` fixture
- [X] T014 [P] [US1] Create `tests/domain/test_songs.py`: 0, 1, 250 and 251 characters after trimming, only spaces, control characters and broken Unicode (FR-005)
- [X] T015 [P] [US1] Create `tests/domain/test_search_limit.py`: one below, at and above the limit; a search 59 seconds old counts and one 60 seconds old does not; the wait is rounded up and is right when several searches must expire, such as after the limit is lowered (FR-008)
- [X] T016 [P] [US1] Create `tests/clients/__init__.py` and `tests/clients/test_spotify.py`, using `httpx2.MockTransport`:
  - the app token is requested with the client credentials, reused, and renewed shortly before it expires
  - a search sends the text, `type=track`, `market`, `limit=10` and the right `offset`. Page 100 is offset 990, and never has a next page (FR-002, FR-004, FR-006)
  - every song detail, artwork widest first, missing artwork, and unplayable songs left out (FR-003). `next_page` follows Spotify's `next`, not `total`
  - 401 renews the token and tries once more only. Nothing else is tried again
  - 429 with a `Retry-After`, without one and with an unreadable one, and with `QUOTA_EXCEEDED`, for both the search and the token request (FR-009)
  - 5xx, a refused client ID, a timeout, a failed connection, invalid JSON and missing fields all raise `SpotifyUnavailableError`
- [X] T017 [P] [US1] Create `tests/services/test_search_storage.py`: saving a result deletes those that are too old. This is the only test that reads a search table
- [X] T018 [P] [US1] Create `tests/routers/test_search.py` (after T012):
  - US1.1 to US1.6, and every status and message in the [contract](contracts/http-api.md#search), including the order of checks and 401 without a login (FR-018). The admin can search. Someone invited, or who left, cannot (FR-001)
  - results are reused by another member, on a second app, and with other capitals and surrounding spaces. They are not reused for another page, or once 10 minutes have passed (FR-007). 20 members making the same search ask Spotify once (SC-002)
  - only searches sent to Spotify count toward the limit, including more results and ones that fail. Saved results do not, and still work over the limit. Searches refused with 422, 409, 403 or 429, or during a pause, do not. 429 has the right `Retry-After`. Another member can still search
  - 31 simultaneous searches by one member give exactly 30 successes, using `all_at_once`
  - after `SpotifyLimitedError`, neither of two apps asks Spotify until the time has passed, saved results still work, and 503 has `Retry-After`. Without a time, the pause is 30 seconds. A shorter pause never replaces a longer one
  - `SpotifyUnavailableError` gives 503 with no `Retry-After` and no pause, and is not saved as a result
- [X] T019 [P] Extend `tests/test_privacy.py`: made-up credentials and an app token appear in no response, error or log, for successful and failed searches through the real client with a `MockTransport` (FR-019, SC-005). Uvicorn's access log leaves out everything after `?`, and search text is not in any log
- [X] T020 Check `tests/` against User Story 1, the search edge cases, FR-001 to FR-009, FR-018, FR-019 and the plan's [table](plan.md#tests), and add anything missing. Run all checks: the tests counted in T001 pass, and each new test fails for the right reason
- [ ] T021 Show the owner the list of tests and the failing run from `tests/`, and **stop until they agree**. Then commit the stubs and tests on their own, and record the hash here as Part A's freeze commit: `_______`

**Checkpoint**: Part A's freeze commit exists

---

## Phase 3: User Story 1 - Search for songs (Priority: P1) 🎯 MVP

**Goal**: A member of the active Party searches Spotify and gets songs with enough detail to pick the right one.

**Independent Test**: With no Spotify account connected, join a Party, search, and get matching songs. Leave, and confirm that searching is refused.

- [ ] T022 **Owner**: add `SPOTIFY_CLIENT_ID` and `SPOTIFY_CLIENT_SECRET` to `.env`, from the prototype's `.env` or Spotify's dashboard. The next task makes them required, so the app and `alembic` need them from then on
- [ ] T023 Give the five settings in `app/config.py` their real rules: ID and secret "none, required" and not blank; `SPOTIFY_COUNTRY` `US`, "Two-letter country"; `SEARCH_LIMIT_PER_MINUTE` 30, "1 to 1,000"; `SEARCH_REUSE_MINUTES` 10, "1 to 60". Also set `hide_input_in_errors`, because pydantic's error for a missing setting repeats the others, including the secret. Add them to `.env.example` and the settings table in `README.md`, and say in the README's setup that `.env` needs the Spotify app's ID and secret (after T022)
- [ ] T024 [P] [US1] Implement `app/domain/songs.py`: "1 to 250 characters after trimming", no control characters or broken Unicode. Move the character check in `app/domain/validation.py` into a function that both use
- [ ] T025 [P] [US1] Implement `app/domain/search_limit.py`
- [ ] T026 [P] [US1] Implement `SpotifyClient` in `app/clients/spotify.py`, following [research §2 and §4](research.md#4-searching): 5-second timeout, one app token in memory behind a lock, and no response bodies or credentials in errors or logs. Log a warning before raising `SpotifyUnavailableError`, saying what failed: the request (token or search) and the status code or the error's type, plus the field name for a missing field, so that a change in Spotify's responses can be diagnosed
- [ ] T027 [US1] Implement `PostgresSearchStorage` in `app/services/search_storage.py` (after T025). Each method runs its own transaction:
  - `count_search` adds the member's row if missing, locks it, and applies `search_limit.py`. A refused search is not added
  - `find_results` and `save_results` use the text "Trimmed and in lower case" as the key. Saving replaces an older result
  - `pause_until` is one statement that keeps the later time: "Never moved earlier"
- [ ] T028 [US1] Implement `check_member` in `app/services/parties.py`, without locking the Party, and `search_songs` in `app/services/search.py` (after T024, T026 and T027): look for saved results, then check the pause, then count the search, then ask Spotify and save. Hold no transaction while waiting for Spotify. On `SpotifyLimitedError`, pause for its time or 30 seconds
- [ ] T029 [US1] Implement the endpoint in `app/routers/search.py` as an ordinary function, not async: login, 422, 409, 403, then 503 or 429 from `search_songs`, with `Retry-After` as the contract says
- [ ] T030 [US1] In `app/main.py`, add a filter to the `uvicorn.access` logger that removes everything after `?`, and set the `httpx2` logger to `WARNING`, because it logs full addresses at `INFO`. Close the Spotify client when the server stops

**Checkpoint**: All checks pass

---

## Phase 4: Finish Part A

- [ ] T031 Update the project structure in `README.md`, which says Spotify is not built yet, and compare `../turntable-spec/description.md` ("Song search") with what was built
- [ ] T032 Do the [manual check for Part A](quickstart.md#part-a-search) with the owner, in `specs/003-spotify-connection-search/quickstart.md`. It calls the real Spotify API (SC-001)
- [ ] T033 Run all checks, and confirm that `git diff <freeze commit> -- tests` matches the changes reported. Then ask the owner about committing and opening the pull request, which also brings in the documents in `specs/003-spotify-connection-search/`

**Checkpoint**: Search is done and can be merged on its own

---

# Part B: Connection

Start from `main` once Part A is merged, on a new branch.

## Phase 5: Stubs

- [ ] T034 [P] Add stub settings to `app/config.py`: `spotify_redirect_uri` and `spotify_return_url` (`str`, default empty) and `spotify_expiry_warning_days` (`int`, default `-1`, no range). Add a made-up `SPOTIFY_REDIRECT_URI` to `.github/workflows/ci.yml`
- [ ] T035 [P] Create `app/domain/spotify_connection.py`:
  - real, for input: the frozen dataclass `StoredConnection` (`account_name`, `expires_at`, `has_refresh_token`). Real, for output: `NotConnected` (`status` only) and `Connected` (`status`, `account_name`, `expires_at`, `expires_soon`), as in the [contract](contracts/http-api.md#get-spotifyconnection)
  - stub: `connection_status(connection: StoredConnection | None, now: datetime, warning: timedelta) -> NotConnected | Connected`
- [ ] T036 [P] Create `app/models/spotify.py` with `SpotifyConnection` and `SpotifyConnectionAttempt`, import them in `app/models/__init__.py`, and create `migrations/versions/0004_create_spotify_connection_tables.py` (real). Follow the [data model](data-model.md#part-b-connection):
  - `spotify_connections`: `id` uuid, primary key, server default `gen_random_uuid()`; `account_id` "Required, unique. References `accounts`"; `spotify_account_id` and `spotify_account_name` text, "Required"; `refresh_token` text, optional, "Emptied when Spotify rejects it"; `expires_at` timestamptz, "Required. 180 days after approval"
  - `spotify_connection_attempts`: `state_hash` bytea, "Primary key. SHA-256 of the random `state`"; `account_id` "Required. References `accounts`"; `started_at` timestamptz, required
  - check the migration as in T006, with `alembic downgrade 0003`
- [ ] T037 Add to `app/clients/spotify.py`:
  - real: `SpotifyRejectedError`, and the frozen dataclass `ApprovedAccount` (`account_id`, `name`, `refresh_token` with `repr=False`)
  - stubs on `SpotifyClient`, which is now also given the redirect address: `authorize_url(state: str) -> str`, `approve(code: str) -> ApprovedAccount`, and `refresh(refresh_token: str) -> str | None`, which returns a replacement token if Spotify sends one
- [ ] T038 Create `app/services/spotify_connection.py` with stubs (after T035 to T037): `start_attempt(sessions, account_id, now) -> str`, `complete_attempt(sessions, spotify, account_id, *, state, code, error, now) -> Outcome`, `check_connection(sessions, spotify, account_id, now, warning) -> NotConnected | Connected` and `disconnect(sessions, account_id)`. `Outcome` is a real `Literal` of `connected`, `cancelled` and `failed`
- [ ] T039 Create `app/routers/spotify.py` with the four endpoints in the [contract](contracts/http-api.md#connection), each only raising `HTTPException(501)` with **no login or admin check**, include it in `app/main.py`, and run all checks

**Checkpoint**: The app behaves as before

---

## Phase 6: Tests and freeze

**Purpose**: Every test for Part B, with the same rules as Phase 2. A refused action also checks that the stored connection did not change

- [ ] T040 Update `tests/conftest.py`: the new settings; `add_connection`, `add_attempt` and a way to read the stored connection in `Database`; and approving and refreshing in `FakeSpotify`, which can replace a refresh token and then reject the old one
- [ ] T041 [P] Extend `tests/test_config.py`: `SPOTIFY_REDIRECT_URI` is required and not blank, `SPOTIFY_RETURN_URL` is empty by default, and `SPOTIFY_EXPIRY_WARNING_DAYS` is 14, "1 to 180", at both ends and just outside
- [ ] T042 [P] Create `tests/domain/test_spotify_connection.py`: every row of the [status table](data-model.md#spotify_connections), at and just either side of the expiry and the start of the warning (FR-014)
- [ ] T043 [P] [US2] Extend `tests/clients/test_spotify.py`:
  - the approval address has the client ID, redirect address, `state`, `show_dialog=true` and exactly the two playback permissions (FR-017)
  - `approve` exchanges the code with the same redirect address and reads the account. It uses Spotify's ID when there is no name, and fails if either permission is missing
  - `refresh` returns a replacement token or `None`. Only `invalid_grant` raises `SpotifyRejectedError`. `invalid_client`, 429, 5xx, timeouts and unreadable responses do not
- [ ] T044 [P] [US2] Create `tests/routers/test_spotify_connection.py` (after T040):
  - US2.1 to US2.4, with exact response bodies. The connection belongs to the admin who made it (FR-016)
  - all four endpoints give 401 without a login and 403 to an ordinary user, with nothing changed (FR-010, FR-018, SC-004). A callback refused this way does not use up the attempt
  - attempts that are reused, unknown, 10 minutes old or another account's fail (FR-012). A failed exchange uses up its attempt. Cancelling with an unknown attempt is `failed`, not `cancelled`
  - two attempts completed in either order: the last one completed is kept
  - each outcome with and without `SPOTIFY_RETURN_URL`, including an address that already has a query (FR-013). Nothing from the request is repeated in the page or the address
- [ ] T045 [US3] Add to `tests/routers/test_spotify_connection.py` (after T044):
  - US3.1 to US3.6. Reconnecting starts a new 180 days, and switching leaves nothing of the old account
  - viewing the status asks Spotify each time (FR-015), but not once the connection has expired or been rejected. A rejection empties the refresh token. A replacement token is saved and used next time
  - Spotify unavailable or limiting requests: the last known status, with nothing changed
  - two status checks at once, with a token that is replaced: both say `connected`
  - disconnecting deletes the row, twice in a row gives 204, and searching still works
- [ ] T046 [P] Extend `tests/test_privacy.py`: the refresh token, access token, code and `state` appear in no log or error, and in no response except `state` in `authorize_url`, for successful, cancelled and failed attempts and every status check. This includes Uvicorn's access log for the callback (FR-019, SC-005)
- [ ] T047 Check `tests/` against User Stories 2 and 3, their edge cases, FR-010 to FR-019 and the plan's [table](plan.md#tests), and add anything missing. Run all checks: earlier tests pass, and each new test fails for the right reason
- [ ] T048 Show the owner the list of tests and the failing run from `tests/`, and **stop until they agree**. Then commit the stubs and tests on their own, and record the hash here as Part B's freeze commit: `_______`

**Checkpoint**: Part B's freeze commit exists

---

## Phase 7: User Story 2 - Connect Spotify (Priority: P2)

**Goal**: The admin approves Turntable on Spotify's page, then sees which account is connected.

**Independent Test**: Connect as the admin, and see the right account and a date 180 days away. An ordinary user can neither connect nor see the status.

- [ ] T049 **Owner**: add `SPOTIFY_REDIRECT_URI=http://127.0.0.1:8000/api/v1/spotify/callback` to `.env`. It is already registered with Spotify
- [ ] T050 Give the three settings in `app/config.py` their real rules: `SPOTIFY_REDIRECT_URI` "none, required" and not blank; `SPOTIFY_RETURN_URL` "empty"; `SPOTIFY_EXPIRY_WARNING_DAYS` 14, "1 to 180". Add them to `.env.example` and `README.md`, which must also say to use `127.0.0.1` instead of `localhost` (after T049)
- [ ] T051 [P] Implement `connection_status` in `app/domain/spotify_connection.py` from the [status table](data-model.md#spotify_connections)
- [ ] T052 [P] [US2] Implement `authorize_url`, `approve` and `refresh` in `app/clients/spotify.py`, following [research §5](research.md#5-connecting)
- [ ] T053 [US2] Implement in `app/services/spotify_connection.py` (after T051 and T052):
  - `start_attempt`: a random `state`, stored only as its hash. Also deletes expired attempts
  - `complete_attempt`: delete the attempt by its hash and account, and commit, before anything else. It is "Usable for 10 minutes". Then turn `error=access_denied` into `cancelled`, and anything else that goes wrong into `failed`. Replace the connection in one statement, only after Spotify has confirmed the account
  - `check_connection`, only far enough to return the stored status without asking Spotify
- [ ] T054 [US2] Implement `GET /spotify/connection`, `POST /spotify/connection-attempts` (201) and `GET /spotify/callback` in `app/routers/spotify.py`, using `AdminAccount`. The callback gives a 303, or a page with status 200 or 400

**Checkpoint**: Every US2 test passes

---

## Phase 8: User Story 3 - Keep the connection working, or end it (Priority: P3)

**Goal**: The admin is warned before the connection expires, and can reconnect, switch or disconnect.

**Independent Test**: Move the time forward to see the warning and then the expiry, and reconnect. Disconnect, and confirm that no Spotify details are left.

- [ ] T055 [US3] Finish `check_connection` in `app/services/spotify_connection.py`: lock the connection's row, refresh with Spotify unless it has expired or been rejected, and save a replacement token. Empty the token only on `SpotifyRejectedError`. Otherwise keep the last known status. Also implement `disconnect`
- [ ] T056 [US3] Implement `DELETE /spotify/connection` (204) in `app/routers/spotify.py`

**Checkpoint**: All checks pass

---

## Phase 9: Finish Part B

- [ ] T057 Update `README.md`, and compare `../turntable-spec/description.md` ("Spotify connection") with what was built
- [ ] T058 Do the [manual check for Part B](quickstart.md#part-b-connection) with the owner, in `specs/003-spotify-connection-search/quickstart.md` (SC-003). Removing Turntable's access also disconnects the prototype, so run its `authorize` command afterwards
- [ ] T059 Run all checks, and confirm that `git diff <freeze commit> -- tests` matches the changes reported. Then ask the owner about committing and opening the pull request, with the task list in `specs/003-spotify-connection-search/tasks.md` checked off

**Checkpoint**: The feature is done

---

## Dependencies

```text
Part A: Stubs → Tests and freeze → US1 → Finish (pull request 1)
Part B: Stubs → Tests and freeze → US2 → US3 → Finish (pull request 2)
```

- US1 needs nothing from the connection. Part B builds on Part A's Spotify client, settings and test tools, so it comes second.
- US3's tests add their own connection, but its reconnecting tests use US2's endpoints.
- T021 and T048 need the owner's agreement. T022, T032, T049 and T058 need the owner to do something.
- CI fails between each freeze and the end of that part, so open each pull request only at its last task.

## Parallel Opportunities

- **Phase 1**: T002 to T005
- **Phase 2**: T013 to T019, once T012 is done. Write them in parallel, but run them one at a time
- **US1**: T024 to T026
- **Phase 5**: T034 to T036
- **Phase 6**: T041 to T044 and T046, once T040 is done
- **US2**: T051 and T052
- **US3**: none, because the endpoint needs the service

```text
Example for US1, after the freeze:
T024 app/domain/songs.py
T025 app/domain/search_limit.py
T026 app/clients/spotify.py
```

## Implementation Strategy

1. **MVP**: Phases 1 to 4. Members can search, with no Spotify account connected. Review and merge it.
2. **Then**: Phases 5 to 9. The admin can connect Spotify, which the playback feature will need.
