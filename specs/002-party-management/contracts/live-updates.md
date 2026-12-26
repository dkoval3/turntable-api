# Live Updates Contract

`GET /api/v1/live` is a stream of Server-Sent Events. It needs only the login cookie, so the browser's `EventSource` works without extra setup.

## Events

| Event | Sent to | Data |
|---|---|---|
| `party` | Every logged-in user | The same as `GET /parties/active` for that user |
| `users` | The admin only | The same as `GET /users` |

```text
event: party
data: {"party":{"id":"6f1c...","name":"Friday","standing":"invited"}}
```

- **On connecting**: the current state is sent straight away, `party` first and then, for the admin, `users`.
- **After that**: an event is sent only when its content has changed for that user. Each one replaces the last, so clients do not combine them.
- **Several changes at almost the same moment** may arrive as one event with the final state.
- **Changes the user may not see** cause no event at all.
- **On a quiet stream**, a comment line (starting with `:`) is sent about every 15 seconds. Clients ignore it, as `EventSource` does.

## What causes an event

| Change | `party` changes for | `users` changes for |
|---|---|---|
| A Party starts or ends | Everyone | The admin |
| The Party is renamed | Everyone | |
| Someone asks to join, or is rejected or invited | That person | The admin |
| Someone joins, is approved, or leaves | That person and all members | The admin |
| The time window changes | Members (which includes the admin)| |
| The default limit changes | The admin, and members without an individual limit | The admin |
| Someone's individual limit changes | That person, if a member and their limit is different | The admin |
| Someone creates an account | | The admin |

## Connecting and disconnecting

| Situation | Result |
|---|---|
| No current login | 401 instead of a stream |
| The login ends by logging out | The stream closes straight away, with nothing more sent |
| The login lapses | The stream closes within `LIVE_CHECK_SECONDS`, with nothing more sent |
| The connection is lost | Reconnect, to any server. The first events are the full current state. `Last-Event-ID` is not used |

Opening the stream counts as using the login, but leaving it open does not.
