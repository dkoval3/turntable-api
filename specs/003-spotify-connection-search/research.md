# Research: Spotify Connection and Song Search

Spotify's behavior was checked with the prototype on 2026-12-29 ([RESULTS.md, test 9](../../../turntable-spec/spotify-prototype/RESULTS.md)) and in its documentation.

## 1. Checks made with the owner

Part B (the connection) relied on two things that Spotify's documentation describes but the first prototype run could not prove. Both were confirmed on 2026-12-29:

- **Account name**: Spotify returns it with only the two playback permissions.
- **Access removed in Spotify's settings**: refreshing gives 400 `invalid_grant`.

## 2. HTTP client

**Decision**: `httpx2` 2.18.1, called from ordinary (not async) endpoints, with a 5-second timeout and no automatic retries.

**Why**: the tests already install it, so it only moves to `requirements.txt` with the two packages it needs. Its `MockTransport` lets tests fake Spotify's responses.

**Rejected**: Spotify libraries such as `spotipy`, which retry and store tokens in their own way.

## 3. Shared state goes in Postgres

**Decision**: saved results, each member's recent searches, and the time until which Spotify refuses searches are stored in Postgres. Only the app's own Spotify token is kept in memory, because each server can get its own.

**Why**: feature 002 requires that any number of servers can run at once. In memory, each server would have its own search limit, and a restart would forget a quota block that can last hours.

**Rejected for the MVP**: Redis, which is another service to run for about 20 people. The owner will consider it afterwards, so search storage sits behind an [interface](data-model.md#search-storage).

**If Redis is added**: it must not evict the search limits or the pause when memory is low, and the pause must survive a restart. Nothing needs copying from Postgres.

## 4. Searching

- **Country**: always sent. Songs that Spotify marks as unplayable are left out.
- **More results**: there is another page when Spotify's `next` is filled in, as its [paging guide](https://developer.spotify.com/documentation/web-api/concepts/api-calls) says.
- **Spotify's `total` is ignored, and never returned**: it changes from page to page. In the prototype (`search-pages`, 2026-12-30), one search gave 27, 44, 64 and 1000 on its first four pages, and the same again when repeated. It returned 200 songs and had more. [Another developer](https://community.spotify.com/forum/en/discussion/7566339/the-total-count-changes-with-each-offset-with-the-spotify-search-api) reports the same, and it was first reported [in 2016](https://github.com/spotify/web-api/issues/201). Clients cannot show a number of results.
- **Repeats**: Spotify can return the same song on two pages. The API passes pages on unchanged, and clients drop repeats.
- **429**: save the time from `Retry-After`, or 30 seconds if it is missing, and refuse searches that need Spotify until then. This covers both ordinary limits and `QUOTA_EXCEEDED`.
- **401**: get a new app token and try once more. Searching is safe to repeat.
- **Search limit**: one row per member holds the times of their recent searches sent to Spotify. Saved results use no quota, so they do not count. Locking it makes simultaneous searches count one at a time, as for failed logins in feature 001.

## 5. Connecting

**Decision**: Spotify's Authorization Code flow. The API makes a random `state`, stores its hash, and gives the client Spotify's address to open. Spotify sends the browser back to the API.

- **Right person**: the return request must have the admin's login cookie, and its `state` must belong to that admin. The cookie is `SameSite=Lax`, so browsers send it when Spotify redirects back.
- **Works once**: the attempt is deleted before anything else happens, so a failed one cannot be reused either.
- **Existing connection**: replaced only after Spotify has confirmed the new account, in one statement.
- **Checking the status**: exchange the refresh token. Only `invalid_grant` means rejected. Anything else, including a timeout or a wrong client secret, keeps the last known status.
- **Replaced tokens**: Spotify sometimes sends a new refresh token, and the old one stops working. The connection's row stays locked during the check, so that two checks at once cannot use a replaced token and wrongly report a rejection. This holds one database connection for a few seconds, which is fine for one admin.

**Rejected**: PKCE without a client secret, because the API can keep a secret.

## 6. Keeping credentials safe

- **Refresh token**: stored as it is, and never returned or logged. It is useless without the client secret, which is not in the database. Encrypting it in the app would add a package and a key to manage. **The production database's disk must be encrypted**, which is an option on AWS.
- **Access log**: Uvicorn logs full addresses, which would include Spotify's approval code. A log filter removes everything after `?`, which also keeps search text out of the logs.
