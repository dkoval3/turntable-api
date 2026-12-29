# HTTP API Contract: Party Creation and Management

Addresses start with `/api/v1`. The login cookie and the error formats are the same as in [feature 001](../../001-user-accounts/contracts/http-api.md). Live updates are in [live-updates.md](live-updates.md).

## Rules for every endpoint

Checks happen in this order, and nothing changes if one fails:

| Status | When |
|---|---|
| 401 | No current login, whatever else is wrong with the request |
| 403 | The endpoint is for the admin only, and this user is not the admin |
| 422 | The body or an ID is invalid. Lists every problem, as for sign-up |
| 409 | `party_id` is not the active Party. The message is "There is no active Party", or "This Party is not active" if another one is |
| 404 | `account_id` is not an existing user |
| 403 or 409 | The user's standing does not allow it, as described below |

Success renews the login cookie. Unknown fields in a body are ignored. Numbers must be JSON integers, so `"10"`, `10.0` and `true` are refused.

## Shared formats

### Party response

What the logged-in user may see. `party` is `null` when none is active. Fields the user may not see are left out.

Not in the Party (`standing` is `none`, `requested`, `rejected`, `invited` or `left`):

```json
{ "party": { "id": "6f1c...", "name": "Friday", "standing": "invited" } }
```

Member:

```json
{
  "party": {
    "id": "6f1c...",
    "name": "Friday",
    "standing": "member",
    "time_window_minutes": 60,
    "song_limit": 10,
    "members": [{ "username": "dane", "display_name": "Dane K" }]
  }
}
```

The admin also gets `"default_song_limit": 10`. `song_limit` is always the user's own limit. `members` is sorted by username, ignoring capitals.

### User list

Admin only. Every account, sorted by username, ignoring capitals.

```json
{
  "users": [
    {
      "id": "b7e2...",
      "username": "sam",
      "display_name": "Sam",
      "standing": "requested",
      "song_limit": 10,
      "individual_song_limit": null
    }
  ]
}
```

- `song_limit` is the limit that applies. `individual_song_limit` is `null` if the user has none.
- With no active Party, every `standing` is `none` and both limits are `null`.
- The waiting requests are the users whose `standing` is `requested`.

## Endpoints for every user

| Endpoint | Success | Refused |
|---|---|---|
| `GET /parties/active` | 200, Party response | |
| `POST /parties/{party_id}/request` | 200, Party response. Asks to join. The `standing` is `requested`, or `member` if the user already had approval | |
| `POST /parties/{party_id}/join` | 200, Party response. Joins with approval | 403 without approval. No request is created |
| `POST /parties/{party_id}/leave` | 200, Party response. No effect if not a member | 409 for the admin, who is told to end the Party instead |
| `GET /live` | 200, a stream. See [live-updates.md](live-updates.md) | |

These `POST` requests have no body, and repeating one has no further effect.

## Endpoints for the admin only

| Endpoint | Success | Refused |
|---|---|---|
| `POST /parties` | 201, Party response | 409 if a Party is already active |
| `PATCH /parties/{party_id}` | 200, Party response | |
| `POST /parties/{party_id}/end` | 204 | |
| `GET /users` | 200, user list | |
| `POST /parties/{party_id}/users/{account_id}/invite` | 204. Approves a waiting request. No effect if already approved | |
| `POST /parties/{party_id}/users/{account_id}/approve` | 204 | 409 without a waiting request |
| `POST /parties/{party_id}/users/{account_id}/reject` | 204 | 409 without a waiting request |
| `PUT /parties/{party_id}/users/{account_id}/song-limit` | 204 | 409 if the user has not been approved |
| `DELETE /parties/{party_id}/users/{account_id}/song-limit` | 204. No effect if there is no individual limit | 409 if the user has not been approved |

### Bodies

`POST /parties`. Only `name` is required:

```json
{ "name": "Friday", "default_song_limit": 10, "time_window_minutes": 60 }
```

`PATCH /parties/{party_id}` takes the same fields, all optional. Fields left out keep their values. If any field is invalid, none are changed.

`PUT .../song-limit`:

```json
{ "song_limit": 15 }
```

| Field | Rule | Message when invalid |
|---|---|---|
| `name` | 1 to 50 characters after removing surrounding spaces | "Must be 1 to 50 characters" |
| `default_song_limit`, `song_limit` | 0 to 100 | "Must be a whole number from 0 to 100" |
| `time_window_minutes` | 1 to 1,440 | "Must be a whole number from 1 to 1440" |

- `null` counts as invalid, not as left out.
- A name that is missing or not text gets "Required, and must be text", and one with control characters or broken Unicode gets "Contains characters that are not allowed", as for display names.
- If the body cannot be read, or is not a JSON object, `field` is `null` and the message is "Must be a JSON object".
