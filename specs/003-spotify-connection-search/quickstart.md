# Quickstart: Spotify Connection and Song Search

First-time setup is in the [README](../../README.md#setup).

## Set up Spotify

1. In the [Spotify developer dashboard](https://developer.spotify.com/dashboard), open the app and add the redirect address `http://127.0.0.1:8000/api/v1/spotify/callback`. Spotify does not accept `localhost`.
2. Add the new [settings](data-model.md#settings) to `.env`. `.env.example` lists them.
3. Update and start the API:

```bash
pip install -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:create_app --factory --reload --timeout-graceful-shutdown 5
```

**Use `http://127.0.0.1:8000/docs`, not `localhost`.** Browsers treat them as different sites, so a login on one does not work on the other.

## Automated checks

```bash
pytest
mypy app tests migrations
ruff check
alembic check
```

None of these call Spotify.

## Manual check

These call the real Spotify API. Use the interactive docs, logged in as the admin.

### Part A: search

| Step | Expected |
|---|---|
| Start a Party and search for `dreams fleetwood mac` | 10 songs with every detail, within 2 seconds. Artwork and links open |
| Search for `  DREAMS Fleetwood Mac ` | The same results, noticeably faster |
| Ask for `page=2` | More songs |
| Search as a user who is not in the Party | 403 |

### Part B: connection

| Step | Expected |
|---|---|
| View the status | `not_connected` |
| Start an attempt, open its address in the same browser, and cancel | A page saying it was cancelled. Still `not_connected` |
| Do it again and approve | Spotify asks only for playback permissions. A page says it is connected. The status has the right name, and a date 180 days away |
| Open the callback address again from the browser's history | It fails, and the status is still `connected` |
| Remove Turntable in Spotify's [app settings](https://www.spotify.com/account/apps/), then view the status | `needs_reconnecting`. This also disconnects the prototype if it uses the same Spotify app |
| Reconnect, then disconnect | `connected`, then `not_connected`. Search still works, and `spotify_connections` is empty |
| Look through the server's output | No `code=`, `state=`, tokens or search text |
