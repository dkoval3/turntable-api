# Research: Party Creation and Management

Items marked **Checked** were run on 2026-12-24 with throwaway code, using the versions already in `requirements.txt` and the local Postgres 18. On 2026-12-25, sections 4, 9, 10 and 13 were updated for the layered [project structure](../../README.md#project-structure), and section 3 was replaced so that several servers can run at once. Choices made in [feature 001](../001-user-accounts/research.md) still apply and are not repeated here.

## 1. No new packages

- **Decision**: use what is already installed. FastAPI 0.168 has its own Server-Sent Events support (`fastapi.sse`).
- **Checked**: it sends the right content type, turns off caching and proxy buffering, keeps the renewed login cookie on the response, and returns an ordinary 401 if the login check fails before the stream starts. It also sends a comment every 15 seconds on a quiet stream, which stops a load balancer closing it as idle.
- **Alternatives considered**: `sse-starlette` (another dependency for the same result).

## 2. What a live update contains

- **Decision**: each event carries the full current state that this user may see, in the same format as the matching `GET`. There are two events: `party`, for everyone, and `users`, for the admin only. Both are sent on connecting. After that, one is sent only when its content differs from the last one sent on that connection.
- **Rationale**:
  - One function decides what each person may see, for both requests and live updates. The two cannot disagree about FR-034.
  - Someone who may not see a change gets the same content as before, so nothing is sent. They cannot even tell that something happened.
  - Reconnecting needs no special handling, because the first events are the full state (FR-027).
  - With tens of users, the full state is a few kilobytes.
- **Consequence**: if two changes happen within a few milliseconds, a connection may get only the final state. For example, two quick renames may arrive as one event with the second name. Nobody is left out of date.
- **Alternatives considered**: a separate event for each kind of change, such as `member_joined`. It needs a permission rule per event, a way to replay missed events, and client code to apply each one.

## 3. How a change reaches the connections

- **Decision**: Postgres tells every server about each change, using `LISTEN/NOTIFY`. `app/changes.py` has two parts:
  - **`announce(session)`** sends a notification as part of the caller's transaction. Each service function that changes something calls it.
  - **`Changes`**, one per server, keeps one connection to Postgres open to receive notifications. When one arrives, it wakes every live connection on that server. Each then reads the current state from Postgres, builds its own user's view, and sends it if it is different.
- **Rationale**: the owner wants to be able to run several servers. With this, a change made through one server reaches people connected to any other, and a client can reconnect to any of them. No server holds anything that another needs.
- **What stays in memory**: one wake-up flag for each live connection open on that server, removed when it closes. A flag cannot fill up, so a slow phone does not use more and more memory.
- **The notification is empty**: it means only "something changed". The state is always read from Postgres, so repeated or late notifications do no harm, and a lost one is corrected at the next read.
- **Sent only on commit**: Postgres holds the notification until the transaction commits and drops it if the transaction is undone. A connection therefore never wakes too early, and an undone change announces nothing.
- **No missed changes**: a live connection starts watching before its first read and clears its flag before each read, so a change during a read causes another read.
- **If the listening connection is lost**: the server logs it, tries again every second, and wakes everyone once it is listening again, in case something changed meanwhile. The regular check ([§5](#5-live-updates-and-logins)) covers longer gaps. The connection also uses short TCP keepalives, because otherwise a silently dropped network could go unnoticed for hours.
- **Starting and stopping**: the app starts listening when the server starts, and stops when it shuts down. A server that starts while Postgres is unavailable keeps trying.
- **Checked** on 2026-12-25, with two real server processes and 20 live connections split between them:
  - All 20 received each of 50 changes made through one server. The slowest took 43 ms, including a small database read.
  - An undone change sent nothing.
  - After both listening connections were cut, a change made before they were back reached everyone in about 1 second.
  - One server stopped while its streams were open, and the other carried on.
- **Not checked**: the TCP keepalives, starting while Postgres is unavailable, and more than 20 connections.
- **Why services announce, not routers**: later changes will come from background work, such as a song ending, with no request involved. It must also happen inside the transaction, which only services have.
- **Easy to miss**: signing up must also call `announce()`, because the admin may see all users. Logging out must too, so that streams using that login stop.
- **Limits**:
  - Each server uses one extra Postgres connection. It must connect directly, because `LISTEN` does not work through a connection pooler that shares connections between transactions, such as PgBouncer in transaction mode.
  - Every change wakes every live connection, and each one reads the state, so queries grow with the number of connected users. That suits about 20 people (roughly 80 small queries for each change, an estimate), but not hundreds.
- **Planned next step for scaling**: each server reads the state once for each change and shares it with all of its live connections, so queries depend on the number of servers instead of users. It is not part of this feature. See [planned enhancements](../../docs/enhancements.md#read-the-state-once-per-server-for-live-updates). If there are ever several active Parties, the notification can also carry the Party's ID, so that only the connections it affects wake.
- **Alternatives considered**:
  - An in-memory object only, which was the first version of this plan. It needs no listening connection, but allows only one server process.
  - Each live connection polling Postgres every second. It has the least code, but adds up to a second of delay and constant load that grows with every open app.
  - Redis (another service to run, for the same result).
  - One listening Postgres connection for each live connection. It needs no flags, but Postgres allows 100 connections by default, so it would run out quickly.

## 4. The live updates endpoint

- **Decision**: an async generator in `services/live.py` decides what to send and when to stop. It gives plain event names and data, and `routers/live.py` only turns them into Server-Sent Events. Database reads run in other threads with `asyncio.to_thread`, because services do not import FastAPI. No database connection is held while waiting.
- **Rationale**: an ordinary generator would hold a thread for the whole evening. There are 40, so 40 open apps would block every other request.
- **Checked**: a generator with no FastAPI code, wrapped by the endpoint, sends the same content as the matching `GET` and is cleaned up when the client disconnects.

## 5. Live updates and logins

- **Decision**: opening the stream requires a login and renews it, like any other request. Before every send, and at least every `LIVE_CHECK_SECONDS` (15), the server checks that the login is still current, without renewing it. If it is not, the stream closes. The check happens after the state is read and before it is sent.
- **Rationale**: a login can end by lapsing, which nothing announces, so waking up regularly is needed. If the check renewed the login, a forgotten open tab would never log out.
- **Reconnecting**: the browser's `EventSource` reconnects by itself when a stream closes. It then gets a 401 and stops trying.
- **Side benefit**: the regular wake-up also reads the state again, so a missed notification is corrected within 15 seconds.

## 6. Shutting down with open streams

- **Checked**: a server with an open stream never finishes a normal shutdown, because it waits for the stream to end. With `--timeout-graceful-shutdown 2` it stopped after about 2 seconds.
- **Decision**: add `--timeout-graceful-shutdown 5` to the documented run command. Without it, `--reload` would hang whenever a client is connected.
- **Accepted**: Uvicorn logs an error with a traceback for each stream it cuts off. It is harmless, and clients reconnect.

## 7. One active Party

- **Decision**: a unique index that covers only Parties with no end time. If starting a Party breaks it, the attempt is refused as "a Party is already active".
- **Checked**: Postgres refuses the second active Party, and allows a new one once the first has ended. Alembic sees no difference between the model and the database, so `alembic check` still works.

## 8. Changes happen one at a time

- **Decision**: every action on a Party first locks its row, with a condition that it has not ended. Joining, leaving, deciding, inviting, changing settings and ending all go through this one function.
- **Rationale**: this settles every race in the spec's edge cases. If ending wins, whoever was waiting finds no active Party. If two decisions race, the second finds no waiting request.
- **Checked**: a second transaction waited for the lock, then found nothing once the first had set the end time.
- **Later use**: the constitution requires queue changes to be applied one at a time for each Party. The queue feature can use the same lock.

## 9. Reading the state

- **Decision**: one function reads the active Party and every account with its standing, in one `REPEATABLE READ` transaction. `services/parties.py` reads the Party and participations. It gets the people from a function in `services/accounts.py`, which runs in the caller's transaction, as `start_login` does, and selects only the ID, username, display name and admin flag. Pure functions in `domain/parties/views.py` then build each person's view.
- **Rationale**:
  - The views can be tested against the FR-034 table without a database.
  - Both queries see the same moment, so nobody is shown members after they have left.
  - Email addresses are never read, so they cannot leak (FR-031).
  - Parties uses accounts through their service, as the README requires.
- **Checked**: the isolation level applies to that transaction only, and the next one is back to normal.

## 10. Showing different people different fields

- **Decision**: three dataclasses in `domain/parties/views.py`, each extending the last: `PartySummary` (anyone), `MemberParty` (adds members, time window and own limit), and `AdminParty` (adds the default limit). Fields someone may not see are left out, not sent as `null`.
- **Rationale**: they mirror the columns of the FR-034 table. `null` already means "no individual limit". FastAPI can return dataclasses directly, so the routers need no second copy of each format, and `domain/` stays free of FastAPI.
- **Checked**: FastAPI returns the right fields for each of the three, and for no Party, both as a response and as a live event.

## 11. Which Party an action refers to

- **Decision**: addresses contain the Party's ID, for example `/parties/{party_id}/join`. Any ID other than the active Party's gets a 409.
- **Rationale**: a phone still showing last week's Party must not affect tonight's.
- **No Party ID in `GET /parties/active` or `GET /users`**: only one Party can be active.

## 12. Requests are part of the list of users

- **Decision**: `GET /users` returns every user with their standing. Waiting requests are the entries with the standing `requested`. There is no separate endpoint for requests.
- **Rationale**: FR-009 and FR-013 need the same fields for the same people, and only the admin may see either.

## 13. Reading request bodies

- **Decision**: as in sign-up, the JSON is read by our own code. A dependency in `routers/dependencies.py` does this after checking the login and the admin account. The rules for names, limits and windows are in `domain/parties/settings.py`, and report problems in the same format as sign-up.
- **Rationale**:
  - **Checked**: if FastAPI reads the body, unreadable JSON returns 422 even without a login. FR-029 requires 401.
  - The existing handler for FastAPI's validation errors says only "Invalid value". FR-025 requires saying what is wrong.
- **Whole numbers**: only JSON integers are accepted. `true` must be refused explicitly, because Python treats it as 1. `"10"` and `10.0` are also refused.
- **Names**: the same rule as display names, so that function moves to `domain/validation.py` and both use it. It also refuses control characters and broken Unicode, which Postgres cannot store.

## 14. Limits of 0

- **Decision**: the individual limit is a nullable column. One pure function, in `domain/song_limits.py`, returns a user's limit. It checks for `None`, not for a false value.
- **Rationale**: in Python, `individual or default` would turn a limit of 0 into the default. The spec calls this out, and it gets its own test.

## 15. Settings

- **Decision**: `DEFAULT_SONG_LIMIT` (10), `DEFAULT_TIME_WINDOW_MINUTES` (60) and `LIVE_CHECK_SECONDS` (15). The first two are copied into the Party when it starts, so later changes do not affect it (FR-035).
- **`LIVE_CHECK_SECONDS`** follows the constitution's rule that timings are settings. It must be 1 to 60.

## 16. Testing live updates

- **Checked**: this version of `TestClient` can read a stream while it is still open, and a change made by another client reaches it. No real server is needed.
- **Decision**: a helper reads events in a background thread and puts them in a queue. Tests take events from it with a time limit, so a missing event fails instead of hanging.
- **Proving that something was not sent**: make the hidden change, then one the user may see, and check that the next event has exactly the expected content. This needs no waiting and cannot pass by being too quick.
- **Checked**: the test client starts the app's listening connection only when it is used in a `with` block. The helper must do this for the app whose stream it reads. Clients that only make changes do not need it.
- **Several servers**: two apps in one test, sharing the test database, stand in for two servers. A change through one must reach a stream on the other.
- **Losing the listening connection**: the test cuts it from the Postgres side, makes a change, and expects the event. The connection has its own name in Postgres, so the test can find it.
- **`LIVE_CHECK_SECONDS` is 60 in tests**, except in the test for lapsed logins. Otherwise the regular check could hide a missing `announce()`.

## 17. Stubs for test-first development

- **Decision**: before any tests, add the real tables and migration, the settings' names, the dataclasses returned to clients, and every new function and endpoint with no behavior. Functions raise `NotImplementedError`. Endpoints return 501, with no login or admin check. The app does not start listening for changes yet.
- **Rationale**: tests can then import everything and pass the type checker, and each fails because behavior is missing. Leaving out the permission checks matters: otherwise the permission tests would pass before being implemented, and nobody would have seen them fail.
- **Why the tables are real**: they are declarations, and the test tools need them to add rows.
- **Settings**: the stub fields have the default `-1` and no range, so the tests for defaults and ranges also fail first.
