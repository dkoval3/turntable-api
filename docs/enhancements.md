# Planned Enhancements

Improvements we intend to make later, but do not need yet. Each says why it can wait and when to do it. This file covers the technical side. Anything that changes what the product does must also be added to `description.md` in `turntable-spec` before it is built.

## Read the state once per server for live updates

**Status**: planned, not started. Follows feature 002 (Party creation and management).

### Problem

When anything changes, Postgres notifies every server, and each server wakes all of its live connections. Every connection then reads the full state for itself, so the number of queries for one change grows with the number of connected users.

Assuming about 4 small queries per connection (the login check, the Party, its participations and the people), with 2 servers:

| Live connections | Queries per change now | With this enhancement |
|---|---|---|
| 20 | about 80 | about 8 |
| 200 | about 800 | about 8 |
| 1,000 | about 4,000 | about 8 |

These are estimates, not measurements. Each read also returns more rows as the number of users grows. The reads share a pool of database connections with ordinary requests, so too many would slow the whole API down.

### Proposed change

When a notification arrives, each server reads the state once and shares it with all of its live connections. Each connection builds its own user's view from that copy, in memory. The server checks all of its connections' logins in one query.

The number of queries then depends on the number of servers, not users. Servers still hold nothing that another server needs, so any number can run at once.

The change should stay mostly in `app/services/live.py`. One function already reads the full state, and separate pure functions build each person's view. The API and clients do not change.

### What it must get right

- **Never send an old state as new.** A change that arrives during a read must cause another read.
- **Keep permissions per person.** The shared copy contains everything, so each connection must send only its own user's view.
- **Keep checking logins.** Nothing may be sent on a connection whose login has ended.
- **Do not let one slow or failed connection delay the others.**

The existing live update tests must pass unchanged. Add a test that the number of queries for one change does not grow with the number of connections.

### When to do it

When either happens:

- a Party is expected to have hundreds of people
- measurements show that live updates miss their target (95% of changes within 2 seconds), or slow down ordinary requests

Until then, separate reads are simpler, and the load from about 20 people is small.

### Related

- [How a change reaches the connections](../specs/002-party-management/research.md#3-how-a-change-reaches-the-connections): the current design

## Support several active Parties

**Status**: planned for after the MVP, not started. This changes what the product does, so `description.md` must be updated first. The constitution also limits the MVP to one admin and one active Party, and only the owner can approve changing that.

### Goal

Let several Parties be active at once, and let any user start and manage their own.

### Already ready

- **Data**: settings belong to each Party. Standings and individual limits are stored per user, per Party.
- **Addresses**: every action on an existing Party includes its ID.
- **Locking**: each Party has its own lock, so Parties do not hold each other up.
- **Rules**: the standings and song limit rules look at one user in one Party.

### What would change

| Area | Change | Clients change? |
|---|---|---|
| One active Party | Drop the index `uq_parties_single_active` in a migration, and the "already active" refusal | No |
| Who runs a Party | Give each Party an owner, and check for that instead of the one admin. This is the largest change | Yes, to let users start and manage Parties |
| `GET /parties/active` | Return a list, or add an endpoint for one Party | Yes |
| `GET /users` | Show standings for a particular Party | Yes |
| Live updates | Say which Party each event is about. Put the Party's ID in the notification, so that only the connections it affects wake | Yes |
| Spotify | Each Party playing at the same time needs its own Spotify account, and the server must track playback for each | Yes, to connect an account |

Existing Parties can be given the admin as their owner, because only the admin could have started them.

### Decisions needed first

- Can someone be in two Parties at once, or run more than one?
- Can everyone see every active Party, or only those they are invited to?
- May someone who runs a Party see every user, as the admin can now?
- What can the admin still do in Parties that others run?

### Until then

Do not add code for this during the MVP. Two habits keep it easy, at no extra cost:

- Pass a Party's ID to queue and playback code, instead of looking up the active Party deep inside it.
- Keep permission checks in one place, so that "is the admin" can become "runs this Party".

### Related

- [One active Party](../specs/002-party-management/research.md#7-one-active-party): the current design
- [Read the state once per server](#read-the-state-once-per-server-for-live-updates): more Parties means more connections, so this may be needed too
