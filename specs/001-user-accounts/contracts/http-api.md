# HTTP API Contract: User Accounts

Requests and responses are JSON. Every address starts with `/api/v1`: `/api` because the API shares `turntable.danekoval.com` with the web app, and `v1` so that a later breaking change can be released as `v2` without breaking installed clients.

## Login cookie

`turntable_login` is set with `HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age=2592000`. `Max-Age` is `LOGIN_LIFETIME_DAYS` in seconds, shown here for the default of 30 days. Every successful response to a request that requires a login sets it again, restarting the 30 days. Its value never appears in a response body. No `Domain` is set, so browsers send it only to `turntable.danekoval.com`, not to other `danekoval.com` addresses.

## Shared formats

**Account**

```json
{
  "username": "dane",
  "email": "dane@example.com",
  "display_name": "Dane K",
  "is_admin": false
}
```

**Error** (401 and 429)

```json
{ "detail": "Wrong username or password" }
```

**Invalid details** (422). Lists every problem found, and never repeats submitted values. `field` is `null` if the JSON itself cannot be read.

```json
{
  "detail": [
    { "field": "username", "message": "This username is already taken" },
    { "field": "password", "message": "Must be 8 to 128 characters" }
  ]
}
```

## POST /api/v1/accounts

Creates an account and logs in. No login needed.

```json
{
  "token": "9f2c4e...",
  "username": "dane",
  "email": "dane@example.com",
  "display_name": "Dane K",
  "password": "..."
}
```

| Status | When | Result |
|---|---|---|
| 201 | Success | Account in the body, login cookie set, token used |
| 401 | Token missing, not text, unknown or already used, or the JSON cannot be read | Nothing changes. The message is the same in every case |
| 422 | Token valid, but other details are invalid or taken | Nothing changes. The token is still usable |

The token is always checked first. Surrounding spaces in it are ignored. Unknown fields, such as `is_admin`, are ignored.

## POST /api/v1/login

Logs in on this device. No login needed.

```json
{ "username": "dane", "password": "..." }
```

| Status | When | Result |
|---|---|---|
| 200 | Success | Account in the body, login cookie set, failure count reset |
| 401 | Wrong password or unknown username | Failure counted. The response is identical in both cases |
| 422 | A field is missing or not text | Not counted, as no password was checked |
| 429 | Username blocked, even if the password is right | `Retry-After` header gives the seconds left. Body says to try again later |

With default settings, the 5th failure in a row returns 401 and starts the block. The next attempt returns 429.

## POST /api/v1/logout

Ends the login on this device only. No request body.

| Status | When | Result |
|---|---|---|
| 204 | Always, including when not logged in | Login ended if there was one, and the cookie is cleared |

## GET /api/v1/accounts/me

Returns the logged-in user's own account. This is the only endpoint, apart from sign-up and login, that returns an email address, and it only returns the user's own.

| Status | When |
|---|---|
| 200 | Logged in. Account in the body, cookie renewed |
| 401 | No login, or it has ended |
