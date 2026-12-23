# Quickstart: User Accounts

How to run the feature and check that it works, once it is implemented. Formats and status codes are in the [HTTP API](contracts/http-api.md) and [commands](contracts/commands.md) contracts.

## Prerequisites

- Python 3.14. If creating the virtual environment fails with an `ensurepip` error, see the note under Setup
- Docker Desktop, running

## Setup

```bash
python3.14 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env          # local settings, including COOKIE_SECURE=false
docker compose up -d --wait   # Postgres (the tests create their own database)
alembic upgrade head
```

**If `python3.14 -m venv` fails**: Homebrew's Python 3.14.11 cannot run pip on macOS 26.2, because it expects a newer system library. Create the environment with uv's own Python instead, then continue from `source`:

```bash
uv venv --seed --managed-python --python 3.14 .venv
```

## Automated tests

```bash
pytest
```

All tests should pass. They use their own database and leave local data alone. They cover every acceptance scenario and edge case in the [spec](spec.md), including:

- **SC-003**: 100 rounds of 10 simultaneous sign-ups with one token, each creating exactly one account
- **SC-007**: simultaneous wrong passwords do not get past the limit
- **SC-008**: no password, token or cookie value appears in the logs

## Type check

```bash
mypy app tests migrations
```

It should report no issues.

## Manual check

Start the server:

```bash
uvicorn app.main:create_app --factory --reload
```

In a second terminal, with the virtual environment active:

```bash
API=http://localhost:8000/api/v1
JSON='Content-Type: application/json'

# 1. Issue a token and sign up with it → 201
TOKEN=$(python -m app.cli create-token)
BODY='{"token":"'$TOKEN'","username":"sam","email":"sam@example.com","display_name":"Sam","password":"local-test-pw"}'
curl -i -c laptop.txt -H "$JSON" -d "$BODY" $API/accounts

# 2. Use the same token again → 401
curl -i -H "$JSON" -d "$BODY" $API/accounts

# 3. Log in on a second device, with different capitals → 200
LOGIN='{"username":"SAM","password":"local-test-pw"}'
curl -i -c phone.txt -H "$JSON" -d "$LOGIN" $API/login

# 4. Log out on the laptop → 204, then laptop 401 and phone 200
curl -i -b laptop.txt -X POST $API/logout
curl -i -b laptop.txt $API/accounts/me
curl -i -b phone.txt $API/accounts/me

# 5. Six wrong passwords → 401 five times, then 429 with Retry-After
for i in 1 2 3 4 5 6; do
  curl -s -o /dev/null -w '%{http_code}\n' -H "$JSON" -d '{"username":"sam","password":"wrong-password"}' $API/login
done

# 6. The right password is refused too → 429, but the phone still works → 200
curl -i -H "$JSON" -d "$LOGIN" $API/login
curl -i -b phone.txt $API/accounts/me

# 7. Create the admin → succeeds, then refuses the second time
python -m app.cli create-admin
python -m app.cli create-admin

rm laptop.txt phone.txt
```

Step 4 deliberately sends the laptop's old cookie after logging out, to show that a kept copy no longer works.

To check the block expiring without a long wait, restart the server with `LOGIN_BLOCK_MINUTES=1`, trigger a new block on another username, and try again after a minute.

## Before calling the feature done

- All tests and the type check pass, and the manual check gives the results above.
- `description.md` still matches what was built.
- The commands and state table in `../CLAUDE.md` are updated.
