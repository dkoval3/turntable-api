# Implementation Plan: Spotify Connection and Song Search

**Branch**: `003-spotify-connection-search` | **Date**: 2026-12-29 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/003-spotify-connection-search/spec.md`

## Summary

Members of the active Party search Spotify through the API, which uses the app's own credentials. The admin connects their Spotify account on Spotify's page, and can check, replace or remove the connection.

It is built in two parts that do not depend on each other, each small enough to review as its own pull request:

- **Part A, search** (User Story 1): one endpoint and three tables
- **Part B, connection** (User Stories 2 and 3): four endpoints and two tables

## Technical Context

**Language/Version**: Python 3.14

**Primary Dependencies**: as in feature 002, plus `httpx2` 2.18.1 for calling Spotify. The tests already install it

**Storage**: PostgreSQL 18

**Testing**: pytest against a real Postgres database, with Spotify replaced by a fake. mypy in strict mode, and Ruff

**Target Platform**: Linux server on AWS; developed on macOS

**Project Type**: Web service

**Performance Goals**: 95% of searches within 2 seconds (SC-001). Spotify took 230 to 560 ms in the prototype

**Constraints**: several servers can run at once, so they share limits and saved results through Postgres ([research §3](research.md#3-shared-state-goes-in-postgres)), behind an interface that Redis could implement after the MVP. At most 10 songs per Spotify request

**Scale/Scope**: about 20 people in a Party; 5 endpoints, 5 tables, 8 settings

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Checked against version 1.2.0.

| Rule | Status | How this plan meets it |
|---|---|---|
| I and II. Queue rules | Not applicable | No queue in this feature |
| III. The API Enforces Every Rule | Pass | Membership, admin and search limit checks are all in the API |
| IV. One replaceable Spotify module | Pass | Only `clients/spotify.py` calls Spotify, and tests replace it |
| IV. Reuse results, respect limits | Pass | Results are saved for 10 minutes. No searches are sent until `Retry-After` has passed |
| IV. Check untested behavior first | Pass | Search and the connection were both checked with the prototype ([research §1](research.md#1-checks-made-with-the-owner)) |
| V. Build Only the MVP | Pass | Traces to "Spotify connection" and "Song search" in `description.md`. A connection belongs to an account, but nothing supports a second admin. The storage interface is [justified below](#complexity-tracking) |
| Technology | Pass | Type hints throughout. Lasting entities have version 4 UUIDs. The [data model](data-model.md) gives the reason for the other keys |
| Configuration | Pass | Eight documented settings, checked at startup. The 10-minute life of an attempt is a security rule, so it is fixed |
| Spotify's terms | Pass | Only the two playback permissions. Only the admin connects. They can reconnect at any time |
| Security | Pass | Credentials are never returned or logged, including in the access log ([research §6](research.md#6-keeping-credentials-safe)) |

**After Phase 1 design**: checked again, with no open items.

## Project Structure

### Documentation (this feature)

```text
specs/003-spotify-connection-search/
├── spec.md
├── plan.md                 # This file
├── research.md             # Decisions and reasons
├── data-model.md           # Tables, status and settings
├── contracts/http-api.md   # Endpoints
├── quickstart.md           # Setup and manual check
├── checklists/requirements.md
└── tasks.md                # Created by /speckit-tasks
```

### Source Code (repository root)

The layers and their rules are in the [README](../../README.md#project-structure). `+` is new and `~` is changed. New folders also get an `__init__.py`.

```text
Part A: search
app/
├── clients/spotify.py          + App token, searching, and turning failures into our own errors
├── domain/songs.py             + Song, a page of songs, and valid search text
├── domain/search_limit.py      + Whether a member may search now, from their recent searches
├── models/search.py            + SavedSearch, RecentSearches, SpotifyPause
├── services/search.py          + Saved results, then the pause, then the limit, then Spotify
├── services/search_storage.py  + SearchStorage (abstract) and PostgresSearchStorage
├── services/parties.py         ~ check_member, for features that need membership
├── routers/search.py           + The search endpoint
├── routers/dependencies.py     ~ The Spotify client and search storage
├── config.py                   ~ Five settings
└── main.py                     ~ Router, Spotify client, search storage, and the access log filter
migrations/versions/0003_create_search_tables.py  +

Part B: connection
app/
├── clients/spotify.py          ~ Approval address, exchanging a code, refreshing, reading the account
├── domain/spotify_connection.py  + The status rules
├── models/spotify.py           + SpotifyConnection, SpotifyConnectionAttempt
├── services/spotify_connection.py  + Start, complete, check and disconnect
├── routers/spotify.py          + The four connection endpoints
├── config.py, main.py          ~ Three settings, router
migrations/versions/0004_create_spotify_connection_tables.py  +

Both: models/__init__.py, requirements*.txt, .env.example, README.md, and placeholder
      settings in tests/conftest.py and .github/workflows/ci.yml
```

**Search storage**: only `PostgresSearchStorage` uses the three search tables. `services/search.py` is given a `SearchStorage` and does not know which kind it is. Only `main.py` chooses the kind. The methods are in the [data model](data-model.md#search-storage).

**Structure Decision**: search and the connection are separate modules in every layer, because they change for different reasons and share only the Spotify client. No database transaction is open while waiting for Spotify, except during the status check ([research §5](research.md#5-connecting)).

## Tests

Each part is built test-first, with the same four stages, freeze and reporting rules as [feature 002](../002-party-management/plan.md#test-driven-development): stubs, tests, freeze, implementation.

Endpoint tests use a fake Spotify client, and the real `PostgresSearchStorage`. They check what the API does and never read the search tables, so they would also work with another kind of storage. The real Spotify client is tested separately, against made-up HTTP responses.

| File in `tests/` | Covers |
|---|---|
| **Part A** | |
| `domain/test_songs.py` | Search text at and just outside its limits, spaces, control characters (FR-005) |
| `domain/test_search_limit.py` | The limit, the rolling 60 seconds, and the seconds left to wait (FR-008) |
| `clients/test_spotify.py` | What is sent, including the country. Every song detail, and missing artwork. Unplayable songs left out. The last page. Renewing the app token. 429 with and without `Retry-After`, `QUOTA_EXCEEDED`, 5xx, timeouts and unreadable responses (FR-002 to FR-004, FR-006, FR-009) |
| `routers/test_search.py` | US1.1 to US1.6 (FR-001). Every status in the contract. Results reused by another member and on a second server, and not after 10 minutes (FR-007, SC-002). A pause covers every server, and saved results still work (FR-009). Simultaneous searches cannot exceed the limit |
| `services/test_search_storage.py` | Saving a result deletes the ones that are too old. This is the only test that reads a search table |
| **Part B** | |
| `domain/test_spotify_connection.py` | Every row of the status table, at its exact boundaries (FR-014) |
| `clients/test_spotify.py` | The approval address and its permissions (FR-017). A replaced refresh token. Only `invalid_grant` counts as a rejection |
| `routers/test_spotify_connection.py` | US2.1 to US2.4 and US3.1 to US3.6 (FR-010, FR-011). The connection belongs to the account that made it (FR-016). Attempts that are reused, expired, unknown or another account's (FR-012). Two attempts. Both kinds of result page (FR-013). The status check asks Spotify each time (FR-015), including two at once with a replaced token, and Spotify unreachable. Disconnecting leaves nothing stored |
| **Both** | |
| `test_config.py` | Defaults, ranges and required settings |
| `test_privacy.py` | No Spotify credential in any response or log, including Uvicorn's access log (FR-019, SC-005) |

Each router file also tests every endpoint without a login, and the admin's endpoints as an ordinary user (FR-018, SC-004). SC-001 and SC-003 are checked by hand in the [quickstart](quickstart.md#manual-check).

## Complexity Tracking

| Extra complexity | Why it is needed | Simpler alternative rejected because |
|---|---|---|
| `SearchStorage`, an abstract class with one implementation | The owner wants to consider Redis after the MVP, and to swap it in without changing the search service or its tests | Using the Postgres class directly, and adding the interface with Redis, saves a few lines. The owner chose to make the boundary explicit from the start (2026-12-29) |

It covers the three search tables only. There is no Redis code, setting or switch, and connection attempts do not use it.
