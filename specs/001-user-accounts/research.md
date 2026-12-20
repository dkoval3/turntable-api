# Research: User Accounts

Items marked **Checked** were run on 2026-12-19 in a temporary environment with Python 3.14 and the versions in [plan.md](plan.md). Database behavior has not been run yet, because Docker was not running. The concurrency tests will cover it.

## 1. Versions

- **Decision**: Python 3.14, PostgreSQL 18, and the latest release of each package. Pin every installed package, including indirect ones, to an exact version.
- **Rationale**: This is a new project, so starting on current versions delays the first forced upgrade.
- **Checked**: all runtime packages install together on Python 3.14 (Apple silicon) with no conflicts and nothing to compile.
- **Checked**: Starlette's `TestClient` now warns that `httpx` is deprecated and asks for `httpx2`, so the tests use `httpx2`.
- **Alternatives considered**: Python 3.11, already on the owner's Mac. FastAPI 0.168 already needs at least 3.11, so it would be the first version dropped.

## 2. Database access

- **Decision**: SQLAlchemy with psycopg, using ordinary (synchronous) functions, and Alembic for schema changes.
- **Rationale**: FastAPI runs synchronous endpoints in a thread pool, which is ample for tens of users and easier to write and test. Alembic is needed because real accounts must survive later schema changes.
- **Alternatives considered**: async SQLAlchemy (more complexity, no benefit at this scale); plain SQL with psycopg (fewer dependencies, but migrations would be done by hand).

## 3. How a device stays logged in

- **Decision**: on sign-up or login, generate a 256-bit random value and set it as a cookie: `HttpOnly`, `Secure`, `SameSite=Lax`, 30 days. Store only its SHA-256 hash. Each authenticated request updates the last-used time and sets the cookie again, restarting the 30 days. Logging out deletes the row.
- **Rationale**:
  - Deleting a row ends a login immediately, as the spec requires.
  - Browsers' built-in SSE client (`EventSource`) cannot send an `Authorization` header but does send cookies. The constitution requires SSE, so a cookie avoids a second login mechanism later.
  - `HttpOnly` keeps page scripts from reading it, and `SameSite=Lax` stops other sites from making logged-in changes.
  - iOS handles cookies by default.
  - A plain SHA-256 hash is enough because the value is random and too long to guess.
- **Hosting**: the owner will host both on AWS at `turntable.danekoval.com`, with the API under `/api`. A load balancer can send `/api/*` to the API and everything else to the web app. The browser then sees one site, so the cookie is never treated as third-party.
- **Why the API includes `/api` in its own addresses**: the load balancer can pass requests on unchanged, and addresses such as `/login` stay free for web app pages.
- **Version**: addresses start with `/api/v1`, as the owner chose. People update the iOS app at different times, so a breaking change would need the old version to keep working for a while. The prefix is set in one place, and nothing else is built for versioning until a `v2` is needed. The load balancer rule stays `/api/*`.
- **Length**: `LOGIN_LIFETIME_DAYS` (30) sets both the cookie's lifetime and the server's check. Only the last-used time is stored, so shortening it also applies to existing logins. Lengthening it reaches a device the next time that device uses the app, when its cookie is renewed.
- **Local development**: `COOKIE_SECURE=false` allows plain HTTP. It defaults to `true`.
- **Checked**: `TestClient` drops `Secure` cookies on `http://`, so tests must use an `https://` base address.
- **Alternatives considered**: JWTs (cannot be ended immediately without also storing them); bearer tokens (do not work with `EventSource`, and the web app would have to keep them where scripts can read them).

## 4. Single-use tokens

- **Decision**: a token is 128 random bits shown as 32 hexadecimal characters. Only its SHA-256 hash is stored. Sign-up runs in one transaction:
  1. Select the unused token row with `FOR UPDATE`. If there is none, return 401.
  2. Check every field, and whether the username or email is taken. If anything is wrong, roll back and return 422.
  3. Hash the password, create the account, mark the token used, create the login, and commit.
- **Rationale**: a second request with the same token waits for the first. It then finds the token used and gets 401, or finds it free if the first one failed. Any failure rolls everything back, so the token stays usable.
- **Same username or email at the same moment, with different tokens**: the unique indexes let only one through. The loser rolls back and runs once more from step 1, which now finds the name taken and reports it normally.
- **Alternatives considered**: marking the token used first and restoring it on failure (a crash in between would lose the token).

## 5. Checking the token before anything else

- **Decision**: the sign-up endpoint reads the raw JSON itself, checks the token, and only then validates the other fields. Its request format is added to the API docs by hand.
- **Rationale**: FR-007 requires 401 whatever else is wrong. FastAPI normally validates the body first and would return 422. Unreadable JSON also returns 401, as it contains no token.
- **Alternatives considered**: sending the token in a header and checking it in a dependency (unreadable JSON would still return 422 first, and the token would be separate from the rest of the form).

## 6. Validation errors

- **Decision**: replace FastAPI's handler for validation errors with one that returns only field names and messages. Set SQLAlchemy's `hide_parameters=True`.
- **Rationale**: **Checked**: with a missing username, FastAPI's default 422 response includes the submitted password. That would break FR-028. SQLAlchemy errors also include submitted values by default, which would reach the logs.
- **Checked**: broken Unicode (a lone surrogate such as `\ud800`) passes validation and would crash later when encoded. Sign-up must reject it with 422, and login must treat it as a wrong username or password.

## 7. Passwords

- **Decision**: Argon2id through argon2-cffi, with 19 MiB of memory, 2 passes and 1 thread.
- **Rationale**: these are OWASP's minimum recommended settings. The library default uses 64 MiB per attempt. With FastAPI's 40 threads, a burst of logins could need about 2.5 GB, against about 0.8 GB with these settings.
- **Checked**: about 23 ms per hash on the owner's Mac.
- **Unknown usernames**: login checks the password against a fixed dummy hash, so response time does not reveal whether the username exists.

## 8. Failed login limit

- **Decision**: one row per attempted username, holding the failure count and the time a block ends. Each login runs in one transaction:
  1. Create the row if it is missing, then lock it.
  2. If a block is active, return 429 with `Retry-After`, without checking the password.
  3. Check the password while holding the lock.
  4. If it is wrong, add 1 to the count. At the limit, set the block and return the count to zero. **Commit**, then return 401.
  5. If it is right, set the count to zero, create the login, and commit.
- **Rationale**: the lock makes attempts on one username run one at a time, so simultaneous guesses are all counted. Rows are created for any username, so nonexistent ones behave the same. The 5th wrong attempt returns 401, and later ones return 429.
- **Key**: the SHA-256 hash of the lowercase username. It has a fixed size for any input, and does not store a password in readable form if someone types one into the username box.
- **Settings**: `LOGIN_FAILURE_LIMIT` (5) and `LOGIN_BLOCK_MINUTES` (15). A changed block length applies to new blocks only.
- **Accepted limitation**: rows are never removed, because "in a row" has no time limit. They are tiny, so this is not a concern at this scale.
- **Accepted limitation**: the limit is per username, as specified. It does not stop someone trying one common password against many usernames.
- **Alternatives considered**: counting in memory (lost on restart); counting on the account row (does not cover nonexistent usernames).

## 9. One admin

- **Decision**: an `is_admin` column with a unique index covering only admin rows. Only the `create-admin` command sets it. Sign-up ignores unknown fields, so sending `is_admin` has no effect.
- **Rationale**: the database refuses a second admin even if the command runs twice at once.

## 10. Commands

- **Decision**: `python -m app.cli create-token` and `python -m app.cli create-admin`, using Python's built-in `argparse`. `create-admin` asks for each detail, and hides the password as it is typed.
- **Rationale**: passwords given as command arguments would be saved in the shell history.

## 11. Tests

- **Decision**: run against a separate Postgres database (`turntable_test`) with the real migrations. The current time is a replaceable dependency.
- **Rationale**: the riskiest rules depend on Postgres locks and indexes, which SQLite or mocks would not reproduce.

## 12. IDs

- **Decision**: data entities use random UUIDs (version 4) as their IDs by default, generated by Postgres. This is the owner's preference, and constitution 1.1.0 makes it the rule for later features. `login_failures` is a counter rather than an entity, so it keeps the username hash as its key.
- **Rationale**: later features will probably show some IDs to clients. A random UUID does not reveal how many records exist or when one was created, and cannot practically be guessed. The API must still check permissions on every request.
- **Alternatives considered**: `bigint` (shorter and easier to read, but countable and guessable); UUID version 7 (faster to index in very large tables, but reveals when the record was created).

## 13. Type checking

- **Decision**: mypy 2.5.0 in strict mode, run on `app`, `tests` and `migrations`. It is a development-only package. Its Pydantic plugin is turned on in `mypy.ini`.
- **Rationale**: the constitution requires type hints and a type checker. Strict mode reports any function without type hints, so one command checks both.
- **Checked**: strict mode accepts sample code using each main package, and catches a missing check for an account that was not found. Without the Pydantic plugin, it wrongly rejects creating the settings object.
- **Alternatives considered**: pyright (also good, but its pip package downloads Node.js to run).
