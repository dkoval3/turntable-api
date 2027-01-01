# HTTP API Contract: Spotify Connection and Song Search

Addresses start with `/api/v1`. The login cookie, error formats and order of checks are the same as in [feature 002](../../002-party-management/contracts/http-api.md): 401, then 403 for admin-only endpoints, then 422, then the rest.

## Search

### `GET /parties/{party_id}/song-search?q=dreams&page=1`

For members of the active Party. `page` is 1 to 100, and 1 if left out.

```json
{
  "songs": [
    {
      "id": "0ofHAoxe9vBkTCp2UQIavz",
      "title": "Dreams - 2004 Remaster",
      "artists": ["Fleetwood Mac"],
      "album": "Rumours (Super Deluxe)",
      "artwork": [{ "url": "https://i.scdn.co/image/...", "width": 640, "height": 640 }],
      "duration_ms": 257800,
      "explicit": false,
      "spotify_url": "https://open.spotify.com/track/0ofHAoxe9vBkTCp2UQIavz"
    }
  ],
  "next_page": 2
}
```

- `next_page` is `null` on the last page.
- `artwork` is widest first, and may be empty.
- A page can have fewer than 10 songs, and can repeat a song from an earlier page. Clients should drop repeats.

| Status | When |
|---|---|
| 422 | `q` is missing, is not 1 to 250 characters after trimming, or contains control characters. `page` is out of range |
| 409 | `party_id` is not the active Party, as in feature 002 |
| 403 | Not a member of the Party |
| 429 | Over the member's search limit, and there is no saved result. `Retry-After` says how many seconds to wait |
| 503 | Spotify is down or limiting requests, and there is no saved result. Includes `Retry-After` if known |

Only searches sent to Spotify count toward the limit, even if Spotify then fails. While Spotify is limiting requests, a search without a saved result gets 503, even if the member is over their limit.

## Connection

Admin only.

### `GET /spotify/connection`

Checks with Spotify first, unless the connection has already expired or been rejected. If Spotify cannot be reached, returns the last known status.

```json
{
  "status": "connected",
  "account_name": "Dane",
  "expires_at": "2027-06-27T20:00:00Z",
  "expires_soon": false
}
```

`status` is `connected`, `needs_reconnecting` or `not_connected`. For `not_connected`, it is the only field.

### `POST /spotify/connection-attempts`

Starts connecting, reconnecting or switching. No body. Returns 201:

```json
{ "authorize_url": "https://accounts.spotify.com/authorize?..." }
```

The client opens this address in the same browser. Spotify always shows its approval page, so that the admin can choose another account.

### `GET /spotify/callback`

Only Spotify sends the browser here, with `state` and either `code` or `error`.

| Outcome | When |
|---|---|
| `connected` | The new connection is saved |
| `cancelled` | The admin did not approve |
| `failed` | Anything else, such as an attempt that is unknown, used, expired or another account's, missing permissions, or Spotify being unavailable |

With `SPOTIFY_RETURN_URL`, this is a 303 to that address with `spotify=<outcome>` added to its query. Without it, it is a small HTML page, with status 200 if connected and 400 otherwise. Neither repeats anything from the request.

Without the admin's login, it is the usual 401 or 403, and the attempt is not used up.

### `DELETE /spotify/connection`

Returns 204 and deletes everything stored about the Spotify account, or does nothing if there is no connection. Spotify has no way for an app to give up its access, so clients should tell the admin that they can also remove Turntable in their Spotify account settings.
