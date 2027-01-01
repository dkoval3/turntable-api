# Data Model: Spotify Connection and Song Search

Five small tables. Times are `timestamptz`. Only `spotify_connections` is a lasting entity with a UUID. The others are short-lived records that are only ever looked up by the key shown, so a UUID would be unused.

## Part A: search

### saved_searches

| Column | Type | Rules |
|---|---|---|
| `search_text` | text | Primary key with `page`. Trimmed and in lower case |
| `page` | integer | 1 to 100 |
| `results` | jsonb | The songs, and whether there is another page |
| `saved_at` | timestamptz | Usable while less than `SEARCH_REUSE_MINUTES` old |

Saving a result also deletes every row that is too old. After changing `SPOTIFY_COUNTRY`, saved results for the old country can appear until they expire.

### recent_searches

| Column | Type | Rules |
|---|---|---|
| `account_id` | uuid | Primary key. References `accounts` |
| `searched_at` | timestamptz[] | This member's searches sent to Spotify in the last 60 seconds. Older ones are dropped when one is added |

### spotify_pauses

| Column | Type | Rules |
|---|---|---|
| `endpoints` | text | Primary key. Only `search` for now |
| `paused_until` | timestamptz | No searches are sent to Spotify before this. Never moved earlier |

### Search storage

The three tables above are only used through `SearchStorage`, an abstract class (`ABC`) that `PostgresSearchStorage` implements:

| Method | Does |
|---|---|
| `count_search(account_id, now, limit)` | Counts a search about to be sent to Spotify, or returns the seconds to wait if the limit is reached. Uses the rule in `domain/search_limit.py` |
| `find_results(search_text, page, now, lifetime)` | Returns saved results that are still usable, if any |
| `save_results(search_text, page, results, now, lifetime)` | Saves results, and deletes those that are too old |
| `paused_until()` | Returns when searches may be sent to Spotify again, if there has been a pause |
| `pause_until(time)` | Pauses searches, never moving the time earlier |

- Each method is one complete action, safe when several servers call it at once. There is no general read or write, because reading and then writing separately would let simultaneous searches exceed the limit.
- Each method runs its own transaction. The search tables are never joined to other tables or changed together with them.
- Whether something has expired is decided from the stored times and the `now` that is passed in.

## Part B: connection

### spotify_connections

| Column | Type | Rules |
|---|---|---|
| `id` | uuid | Primary key |
| `account_id` | uuid | Required, unique. References `accounts`. The Turntable account it belongs to |
| `spotify_account_id` | text | Required. Spotify's `account_id` |
| `spotify_account_name` | text | Required. The Spotify ID if the account has no name |
| `refresh_token` | text | Emptied when Spotify rejects it |
| `expires_at` | timestamptz | Required. 180 days after approval |

Reconnecting or switching overwrites the whole row. Disconnecting deletes it.

**Status**, a pure function of the row, the current time and the warning setting. The first match applies:

| Condition | `status` | `expires_soon` |
|---|---|---|
| No row | `not_connected` | |
| No refresh token, or `expires_at` has passed | `needs_reconnecting` | false |
| `expires_at` is within `SPOTIFY_EXPIRY_WARNING_DAYS` | `connected` | true |
| Otherwise | `connected` | false |

### spotify_connection_attempts

| Column | Type | Rules |
|---|---|---|
| `state_hash` | bytea | Primary key. SHA-256 of the random `state` |
| `account_id` | uuid | Required. References `accounts` |
| `started_at` | timestamptz | Usable for 10 minutes |

Deleted when used. Starting an attempt also deletes expired ones.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `SPOTIFY_CLIENT_ID` | none, required | The Spotify app |
| `SPOTIFY_CLIENT_SECRET` | none, required | Its secret |
| `SPOTIFY_COUNTRY` | `US` | Two-letter country that songs must be available in |
| `SEARCH_LIMIT_PER_MINUTE` | 30 | Searches sent to Spotify for each member in any 60 seconds (1 to 1,000) |
| `SEARCH_REUSE_MINUTES` | 10 | How long results are reused (1 to 60) |
| `SPOTIFY_REDIRECT_URI` | none, required (Part B) | This API's callback address, exactly as registered with Spotify |
| `SPOTIFY_RETURN_URL` | empty (Part B) | Client address to send the admin to after connecting. If empty, the API shows a simple page |
| `SPOTIFY_EXPIRY_WARNING_DAYS` | 14 (Part B) | How early the expiry warning starts (1 to 180) |
