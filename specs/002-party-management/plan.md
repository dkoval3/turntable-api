# Implementation Plan: Party Creation and Management

**Branch**: `002-party-management` | **Date**: 2026-12-24 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/002-party-management/spec.md`

## Summary

The admin starts, configures and ends a Party. Users ask to join or accept an invite, and can leave and come back. Everyone connected sees changes as they happen.

The feature adds two tables, one live updates stream and 13 other endpoints to the existing app, with no new packages. Every change locks the Party's row, so simultaneous actions happen one at a time. Postgres tells every server about each change, so the app can run on several servers. Pure functions in `domain/` decide what each person may see, and both ordinary requests and live updates use them. The code follows the layers described in the [README](../../README.md#project-structure).

It is built test-first, as the owner asked: stubs, then every test, then a freeze, then the implementation. See [Test-driven development](#test-driven-development).

## Technical Context

**Language/Version**: Python 3.14

**Primary Dependencies**: FastAPI 0.168.3 (including its Server-Sent Events support), SQLAlchemy 2.1.10, Alembic 1.20.1, psycopg 3.3.10, Uvicorn 0.58.0. Nothing new

**Storage**: PostgreSQL 18

**Testing**: pytest 9.2.0 with FastAPI's `TestClient`, against a real Postgres database. mypy 2.5.0 in strict mode, and Ruff 0.17.8

**Target Platform**: Linux server on AWS; developed on macOS

**Project Type**: Web service

**Performance Goals**: with 20 live connections, at least 95% of changes arrive within 2 seconds (SC-003). The correct state arrives within 5 seconds of reconnecting (SC-007)

**Constraints**: any number of servers must be able to run at once, so none may hold state that another needs. Each keeps one direct Postgres connection for notifications, not through a transaction-mode pooler ([research §3](research.md#3-how-a-change-reaches-the-connections))

**Scale/Scope**: about 20 people in a Party and tens of accounts; 14 endpoints, 2 tables, 3 settings

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Checked against version 1.2.0.

| Rule | Status | How this plan meets it |
|---|---|---|
| I. The App Owns the Queue | Not applicable | No queue in this feature |
| II. Queue Rules Are Tested First | Pass | The one song limit rule here, which limit applies to a user, is a pure function with its tests written first. Counting songs belongs to the queue feature. `description.md` has no worked queue example for this feature |
| III. The API Enforces Every Rule | Pass | Every permission and limit is checked in the API. Changes to a Party run one at a time under a row lock. Updates are pushed to clients |
| IV. Spotify Is an Unreliable, Limited Dependency | Not applicable | No Spotify calls |
| V. Build Only the MVP | Pass | Traces to "Parties" and "Song limits" in `description.md`. One active Party and one admin. Nothing from the spec's "Not included" list |
| Technology | Pass | REST for actions and SSE for updates. Type hints throughout. Version 4 UUIDs for both tables. No new packages |
| Technology: full state on reconnect | Pass | The first events on every connection are the full state |
| Configuration | Pass | Both Party defaults and the live check interval are settings with defaults and ranges, checked at startup and documented. The maximum name length, limit and window are input rules, which may be fixed in code |
| Security | Pass | No secrets are added. Email addresses are never read for this feature. Live updates stop when the login ends |
| Workflow: tests cover permissions and rejections | Pass | Every endpoint is tested without a login and, if for the admin only, as an ordinary user |

**After Phase 1 design**: checked again, with no violations.

## Project Structure

### Documentation (this feature)

```text
specs/002-party-management/
├── spec.md
├── plan.md              # This file
├── research.md          # Decisions and reasons
├── data-model.md        # Tables, standings and settings
├── quickstart.md        # How to run and check the feature
├── contracts/
│   ├── http-api.md      # Endpoints
│   └── live-updates.md  # The event stream
├── checklists/
│   └── requirements.md
└── tasks.md             # Created by /speckit-tasks
```

### Source Code (repository root)

The layers and their rules are in the [README](../../README.md#project-structure). New files are marked `+`, and changed ones `~`. New folders also get an `__init__.py`.

```text
app/
├── changes.py              + Announces changes through Postgres; wakes this server's live connections
├── config.py               ~ Three settings
├── main.py                 ~ Includes the new routers; listens for changes while the server runs
├── routers/
│   ├── dependencies.py     ~ Replaceable clock, admin check, reading a JSON body
│   ├── live.py             + The event stream
│   └── parties.py          + Party endpoints and the list of users
├── services/
│   ├── accounts.py         ~ Sign-up announces a change; lists people without their emails
│   ├── live.py             + Decides what to send on one connection, and when to stop
│   ├── logins.py           ~ Logout announces a change; a login check that does not renew
│   └── parties.py          + Party actions and transactions; reads the state for the views
├── domain/
│   ├── accounts.py         ~ Uses validation.py; adds Person, which has no email
│   ├── song_limits.py      + Which limit applies to a user
│   ├── validation.py       + Problem and the name check, shared by accounts and parties
│   └── parties/
│       ├── settings.py     + Valid names, limits and time windows
│       ├── standings.py    + How each action changes a user's standing
│       └── views.py        + Who sees what
└── models/
    ├── __init__.py         ~ Imports the new tables
    └── parties.py          + Party, Participation

migrations/versions/
└── 0002_create_party_tables.py  +

tests/
├── conftest.py             ~ New settings, clock, and helpers that add Parties and participations
├── test_changes.py         + Announcing, waking connections, and recovering a lost Postgres connection
├── test_config.py          ~ Three settings
├── domain/
│   ├── test_song_limits.py + Which limit applies
│   └── parties/
│       ├── test_settings.py    +
│       ├── test_standings.py   +
│       └── test_views.py       +
└── routers/
    ├── conftest.py         + Helper that starts the app and reads live events with a time limit
    ├── test_live.py        + US6
    └── parties/
        ├── test_start_end.py   + US1
        ├── test_join.py        + US2
        ├── test_invite.py      + US3
        ├── test_leave.py       + US4
        ├── test_settings.py    + US5
        ├── test_permissions.py + 401, 403 and no email addresses, for every new endpoint
        └── test_concurrency.py + Simultaneous actions

app/cli.py                  ~ One import, because Problem moves to validation.py
.env.example, README.md     ~ Settings, the run command, the direct Postgres connection and the structure
```

**Structure Decision**: follow the README's layers. The choices it leaves open:

- **`domain/parties/` is a folder**, because standings, settings and views are separate concerns. `song_limits.py` stays outside it, because the queue feature will use it too.
- **`domain/validation.py`** takes `Problem` and the name check out of `domain/accounts.py`. Otherwise Parties would depend on account rules. This is the only existing code that moves.
- **`changes.py` is a top-level module**, like `db.py`: services in every feature use it, and it belongs to none of them.
- **The Party tests are a folder**, because one `test_parties.py` for five stories would be too long. There is no new file in `tests/services/`, because the endpoints reach every service function.

Imports go one way: routers → services → `domain/` and `models/`. `models/parties.py` also imports the list of standings from `domain/`, which imports no other layer.

## Test-driven development

The whole feature's tests are written before any of its behavior. There are four stages, and each must finish before the next starts.

### Stage 1: Stubs

Just enough for tests to import, pass the type checker and add rows ([research §17](research.md#17-stubs-for-test-first-development)):

- **Real**: the two tables with their migration, the dataclasses returned to clients, the list of standings, the error classes, the replaceable clock, and moving `Problem` and the name check to `validation.py`
- **Stubs**: new functions raise `NotImplementedError`. Endpoints return 501 and do not check logins or permissions. The three settings default to `-1` with no range

**Done when**: the existing 131 tests, `mypy`, `ruff check` and `alembic check` all pass.

### Stage 2: Tests

Write every test in the table below, from the spec and contracts and not from any planned code. Rules:

- Put tests in the folder that matches the layer. Test through the HTTP API in `tests/routers/`, pure rules in `tests/domain/`, and `changes.py` directly.
- Each story adds its own rows with the test helpers, so its tests do not depend on another story working.
- A refused action must check both the status and that nothing changed.
- "Not sent" is tested by following the hidden change with a visible one, and comparing the next event exactly ([research §16](research.md#16-testing-live-updates)).
- Every wait has a time limit.

**Done when**: `mypy` and `ruff check` pass, the existing 131 tests still pass, and **every new test fails because behavior is missing**: a 501, a `NotImplementedError`, or a wrong setting. A test that fails for another reason, such as a typo, is fixed now. A test that already passes proves nothing yet, so it is strengthened now.

### Stage 3: Freeze

1. Check the tests against every acceptance scenario, edge case and requirement in the spec.
2. Show the owner the list of tests and the failing run.
3. Commit the stubs and tests on their own, once the owner agrees to the commit. This is the **freeze commit**.

### Stage 4: Implementation

Build one story at a time, in this order. After each, its tests, all earlier tests and `mypy` must pass. Tests for later stories keep failing until their turn.

1. **Shared parts**: settings, everything in `domain/`, `changes.py`, reading the state, the Party lock, the admin check, and reading request bodies
2. **US1** Start and end → **US2** Ask to join → **US3** Invite → **US4** Leave → **US5** Settings
3. **US6** Live updates, including listening while the server runs, and the announcements in sign-up and logout
4. **Finish**: documentation, the manual check in the [quickstart](quickstart.md), and a comparison with `description.md`

Do not open the pull request until everything passes, because CI fails between the freeze and the end.

### Changing a test after the freeze

Nothing in `tests/`, including each `conftest.py`, may change during Stage 4, with two exceptions:

- the test itself is wrong, meaning that it contradicts the spec or contracts, or cannot pass for a correct implementation
- the spec has changed

"The implementation does something else" is not a reason. If the spec is unclear or seems wrong, stop and ask the owner before changing either.

Each change must be reported to the owner in the response for that piece of work, in this form, and made separately from implementation changes where possible:

| Test | Before | After | Reason | Spec or contract reference |
|---|---|---|---|---|

This includes removing, skipping or loosening a test, changing a time limit, and changing test helpers. A missing case found later may be added, and is reported in the same way. If nothing changed, say so. Before the feature is called done, `git diff <freeze commit> -- tests` must match what was reported.

## Where each requirement is tested

`US1.3` means User Story 1, acceptance scenario 3. Paths are inside `tests/`.

| File | Covers |
|---|---|
| `test_config.py` | Defaults, both ends of each range, just outside them, and the error naming the setting (FR-020, FR-021) |
| `test_changes.py` | An announced change wakes every connection on every server. An undone transaction wakes none. After the Postgres connection is lost, listening resumes and everyone is woken. Closed connections are forgotten |
| `domain/test_song_limits.py` | Which limit applies, including an individual limit of 0 and a default of 0 (FR-023) |
| `domain/parties/test_settings.py` | Values at and just outside each range. `true`, `"10"`, `10.0`, `10.5` and `null`. Several problems at once. Names with spaces, control characters or broken Unicode (FR-019 to FR-021, FR-025) |
| `domain/parties/test_standings.py` | Every cell of the [standings table](data-model.md#changes-of-standing) (FR-008, FR-010 to FR-012, FR-014 to FR-016) |
| `domain/parties/test_views.py` | Every cell of the FR-034 table, for all six standings and the admin (FR-024, FR-032, FR-033) |
| `routers/parties/test_start_end.py` | US1.1 to US1.7. Choosing the limit, the window, both or neither (FR-001). Changed defaults affect only the next Party, including after a restart (FR-035). A restart keeps members, invites, requests and settings. Nothing carries over (FR-006). An ended Party's ID is refused by every action and leaves the current Party unchanged |
| `routers/parties/test_join.py` | US2.1 to US2.7. Joining without approval is refused and creates no request. Asking with approval joins straight away. A member asking or joining again changes nothing. Deciding without a waiting request is refused |
| `routers/parties/test_invite.py` | US3.1 to US3.7. Unknown user. The list with no active Party. Inviting someone who left |
| `routers/parties/test_leave.py` | US4.1 to US4.4. Leaving twice. Leaving without being a member. Logging out does not end membership |
| `routers/parties/test_settings.py` | US5.1 to US5.8. Unreadable JSON. Several problems at once, with nothing changed. Each invalid kind of value once per endpoint, as the full ranges are tested in `domain/`. Limits for someone invited, a member, left, and the admin. Limits for someone not approved. A limit survives leaving (FR-017) |
| `routers/test_live.py` | US6.1 to US6.7. Every row of "What causes an event" in the contract. Reconnecting gives the full state (SC-007). Logging out and lapsing close the stream, and an open stream does not renew the login (FR-028). 20 connections within 2 seconds (SC-003), split between two apps that share a database |
| `routers/parties/test_permissions.py` | Every new endpoint, including the stream, without a login, and with unreadable JSON, returns 401 (FR-029). Every admin endpoint as an ordinary user, member or not, returns 403 and changes nothing (FR-030, SC-006). No response or event contains an email address (FR-031, SC-008) |
| `routers/parties/test_concurrency.py` | 100 rounds of 10 simultaneous starts (SC-004). Ending against asking, joining and approving. Approving against rejecting. The same user asking several times at once |

SC-001 and SC-002 need no tests of their own: starting a Party is one request, and US2.2 joins with two. SC-005 is covered by the joining and concurrency tests.

## Complexity Tracking

No constitution violations to justify.
