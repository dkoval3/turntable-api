# Quickstart: Party Creation and Management

How to check the feature once it is implemented. Formats are in the [HTTP API](contracts/http-api.md) and [live updates](contracts/live-updates.md) contracts.

## Setup

Follow the [README](../../README.md#setup), then apply the new migration:

```bash
source .venv/bin/activate
docker compose up -d --wait
alembic upgrade head
```

There are no new packages. The new settings all have defaults, so `.env` needs no changes.

## Automated checks

```bash
pytest
mypy app tests migrations
ruff check
alembic check
```

All should pass. `pytest` covers every acceptance scenario and edge case in the [spec](spec.md). The [plan](plan.md#where-each-requirement-is-tested) lists where.

To confirm that the tests were not changed during implementation, compare them with the commit where they were frozen:

```bash
git diff <freeze commit> -- tests
```

It should show nothing, or only changes that were reported with a reason.

## Manual check

Start the server. The time limit lets it stop while live updates are open:

```bash
uvicorn app.main:create_app --factory --reload --timeout-graceful-shutdown 5
```

In another terminal, start a second server, to check that changes made through one reach people connected to the other:

```bash
uvicorn app.main:create_app --factory --port 8001 --timeout-graceful-shutdown 5
```

In a third terminal, with the virtual environment active, log in as the admin and create a guest. If there is no admin yet, run `python -m app.cli create-admin` first. Replace the admin's details below with yours:

```bash
API=http://localhost:8000/api/v1
JSON='Content-Type: application/json'

curl -c admin.txt -H "$JSON" -d '{"username":"ADMIN","password":"PASSWORD"}' $API/login
TOKEN=$(python -m app.cli create-token)
curl -c guest.txt -H "$JSON" -d '{"token":"'$TOKEN'","username":"guest1","email":"guest1@example.com","display_name":"Guest","password":"local-test-pw"}' $API/accounts
```

Open live updates in two more terminals, from the same folder, and leave them running. The guest's uses the second server:

```bash
curl -N -b admin.txt http://localhost:8000/api/v1/live
```

```bash
curl -N -b guest.txt http://localhost:8001/api/v1/live
```

The admin's shows a `party` and a `users` event. The guest's shows only `party`. Then, in the third terminal:

```bash
# 1. The guest cannot start a Party → 403. The admin can → 201, and a second is refused → 409
curl -i -b guest.txt -H "$JSON" -d '{"name":"Friday"}' $API/parties
curl -i -b admin.txt -H "$JSON" -d '{"name":"Friday"}' $API/parties
curl -i -b admin.txt -H "$JSON" -d '{"name":"Saturday"}' $API/parties

PARTY=$(curl -s -b admin.txt $API/parties/active | python -c 'import json,sys; print(json.load(sys.stdin)["party"]["id"])')
GUEST=$(curl -s -b admin.txt $API/users | python -c 'import json,sys; print(next(u["id"] for u in json.load(sys.stdin)["users"] if u["username"]=="guest1"))')

# 2. Join without approval → 403. Ask → 200 "requested". Approve → 204
curl -i -b guest.txt -X POST $API/parties/$PARTY/join
curl -i -b guest.txt -X POST $API/parties/$PARTY/request
curl -i -b admin.txt -X POST $API/parties/$PARTY/users/$GUEST/approve

# 3. An individual limit of 0, then a new default → the guest's limit stays 0
curl -i -b admin.txt -X PUT -H "$JSON" -d '{"song_limit":0}' $API/parties/$PARTY/users/$GUEST/song-limit
curl -i -b admin.txt -X PATCH -H "$JSON" -d '{"default_song_limit":5}' $API/parties/$PARTY
curl -b guest.txt $API/parties/active

# 4. An invalid change → 422 listing both problems, and nothing changes
curl -i -b admin.txt -X PATCH -H "$JSON" -d '{"name":"","time_window_minutes":0}' $API/parties/$PARTY

# 5. Leave → no member list. Rejoin → 200 without approval, and the limit is still 0
curl -b guest.txt -X POST $API/parties/$PARTY/leave
curl -b guest.txt -X POST $API/parties/$PARTY/join

# 6. End → 204. Joining it again → 409
curl -i -b admin.txt -X POST $API/parties/$PARTY/end
curl -i -b guest.txt -X POST $API/parties/$PARTY/join

# 7. Log the guest out → the guest's live updates close
curl -i -b guest.txt -X POST $API/logout

rm admin.txt guest.txt
```

Watch the two live terminals throughout:

- Each successful step appears at once in the terminals that may see it.
- The guest's terminal never shows a list of users or the default limit, and shows members only while the guest is in the Party.
- Changing the default in step 3 sends the guest nothing, because their own limit does not change.
- No email address appears in either terminal.

Finally, start another Party, stop the first server with Ctrl+C while the admin's live updates are open, and start it again. It should stop within about 5 seconds, and the Party should still be active.
