# Feature Specification: Spotify Connection and Song Search

**Feature Branch**: `003-spotify-connection-search`

**Created**: 2026-12-29

**Status**: Draft

**Input**: User description: "Connecting Spotify and searching for songs: the admin connects their Spotify account, can see whether it is connected, and can reconnect it. Party members can search for songs and see each one's title, artists, artwork and length. The queue, playback and skipping are not included. The admin's Spotify account must not be hardcoded, because more people may host Parties after the MVP. Search uses the app's own Spotify credentials, so it does not depend on the admin's account."

The owner settled the open questions in an interview on 2026-12-28. Anything decided without asking is listed under Assumptions.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Search for songs (Priority: P1)

A member of the active Party types some text and gets matching songs from Spotify, with enough detail to pick the right one.

**Why this priority**: Everyone at a Party uses search, and it works without the admin's Spotify account.

**Independent Test**: With no Spotify account connected, join a Party, search, and confirm that matching songs are returned. Leave, and confirm that searching is refused.

**Acceptance Scenarios**:

1. **Given** a member of the active Party, **When** they search for a song, **Then** they get up to 10 matches, each with its title, artists, album, artwork, length, whether it is explicit, and a link to it on Spotify.
2. **Given** a search with more than 10 matches, **When** the member asks for more, **Then** they get the next 10.
3. **Given** a search with no matches, **When** the member searches, **Then** they get an empty list and not an error.
4. **Given** a user who is not a member of the active Party, or no active Party, **When** they search, **Then** the attempt is refused.
5. **Given** a search made less than 10 minutes ago, **When** any member makes the same search, **Then** they get the saved results and Spotify is not asked again.
6. **Given** a member with 30 searches sent to Spotify in the last minute, **When** they make a search with no saved results, **Then** the attempt is refused and they are told when to try again. They can still get saved results, and other members can still search.

---

### User Story 2 - Connect Spotify (Priority: P2)

The admin connects their Spotify account by approving Turntable on Spotify's own page, then sees that it is connected and to which account.

**Why this priority**: The playback feature cannot be built without it, but nothing in this feature depends on it.

**Independent Test**: Connect as the admin and confirm that the status shows the right Spotify account and an expiry date 180 days away. Confirm that an ordinary user can neither connect nor see the status.

**Acceptance Scenarios**:

1. **Given** no connected account, **When** the admin views the status, **Then** it is "not connected".
2. **Given** no connected account, **When** the admin approves Turntable on Spotify's page, **Then** the status is "connected", with the Spotify account's name and the expiry date.
3. **Given** the admin is on Spotify's page, **When** they cancel or something goes wrong, **Then** they are told that it did not work, and any existing connection is unchanged.
4. **Given** an ordinary user, **When** they try to connect, disconnect or view the status, **Then** the attempt is refused and nothing changes.

---

### User Story 3 - Keep the connection working, or end it (Priority: P3)

The admin is warned before the connection expires and reconnects. They can also switch to another Spotify account or disconnect.

**Why this priority**: It matters only once an account is connected, and the first expiry is 180 days later.

**Independent Test**: Move the time forward to see the warning and then the expiry, and reconnect. Disconnect, and confirm that no Spotify details are left.

**Acceptance Scenarios**:

1. **Given** a connection that expires in 14 days or less, **When** the admin views the status, **Then** it is still "connected", and is marked as expiring soon.
2. **Given** a connection that has expired, or that the admin has removed in their Spotify settings, **When** they view the status, **Then** it is "needs reconnecting".
3. **Given** any existing connection, **When** the admin reconnects with the same account, **Then** the status is "connected" and a new 180 days begin.
4. **Given** a connected account, **When** the admin connects a different one, **Then** it replaces the first, whose stored details are deleted.
5. **Given** any existing connection, **When** the admin disconnects, **Then** the status is "not connected" and all stored Spotify account details are deleted immediately.
6. **Given** an active Party, **When** the admin disconnects or switches account, **Then** it takes effect, the Party stays active, and members can still search.

### Edge Cases

- **Someone else tries to complete the admin's connection attempt, or an attempt is reused or older than 10 minutes**: it is refused, and any existing connection is unchanged.
- **Two attempts are completed**: the last one completed is kept.
- **Disconnecting when nothing is connected**: has no further effect.
- **Spotify cannot be reached while the admin views the status**: the last known status is shown. Only Spotify rejecting the connection, or its expiry, means "needs reconnecting".
- **Spotify is down or limiting requests during a search**: the member is told that search is unavailable, and when to try again if Spotify says so. Saved results still work. While Spotify is limiting requests, the app sends it no more searches.
- **Search text that is empty or too long**: refused with an explanation, without asking Spotify.

## Requirements *(mandatory)*

### Functional Requirements

**Search**

- **FR-001**: Members of the active Party, including the admin, MUST be able to search Spotify's songs by text. Everyone else MUST be refused.
- **FR-002**: Search MUST use the app's own Spotify credentials, and MUST work whether or not a Spotify account is connected.
- **FR-003**: Each result MUST include Spotify's identifier for the song and the details in User Story 1, scenario 1, as Spotify provides them.
- **FR-004**: Results MUST come in pages of up to 10, in Spotify's order, for as many as Spotify offers.
- **FR-005**: Search text MUST be 1 to 250 characters long after removing surrounding spaces.
- **FR-006**: Results MUST be limited to songs available in one country, which MUST be configurable and is the United States by default.
- **FR-007**: Results MUST be reused for the same search and page by any member for 10 minutes (configurable), and MUST NOT be used after that. Capitals and surrounding spaces do not make a search different.
- **FR-008**: Each member MUST be limited to 30 searches sent to Spotify in any 60 seconds (the number is configurable). Asking for more results counts too, unless they are saved. Saved results never count, and MUST still work once the limit is reached.
- **FR-009**: When Spotify limits requests, the app MUST NOT send it more searches until the time Spotify gives has passed.

**Connection**

- **FR-010**: The admin MUST be able to connect, reconnect, switch and disconnect a Spotify account at any time, including during a Party. Everyone else MUST be refused, and MUST NOT see the status.
- **FR-011**: The admin MUST approve the connection on Spotify's own page. Turntable MUST NOT ask for a Spotify password.
- **FR-012**: A connection attempt MUST work only once, only for the admin who started it, and only for 10 minutes.
- **FR-013**: Afterwards, the admin's browser MUST be sent to a configurable client address with the outcome. If none is configured, it MUST show a simple page with the outcome.
- **FR-014**: The status MUST be "not connected", "connected" or "needs reconnecting". Unless it is "not connected", it MUST include the Spotify account's name and the expiry date. It MUST be marked as expiring soon from 14 days before (configurable).
- **FR-015**: Viewing the status MUST check with Spotify that the connection still works.
- **FR-016**: A connection MUST belong to the account of the admin who made it. No Spotify account may be fixed in code or settings.
- **FR-017**: Connecting MUST ask only for permission to read and control playback.

**Security**

- **FR-018**: Everything in this feature MUST require a current login. Without one, it MUST fail with 401.
- **FR-019**: Spotify credentials MUST NOT be logged or sent to clients.

### Key Entities

- **Spotify connection**: permission for Turntable to use one Spotify account. Belongs to one Turntable account, which has at most one. Has the Spotify account's identity and name, its credentials, when it expires, and whether Spotify has rejected it.
- **Connection attempt**: an unfinished request to connect, belonging to the admin who started it. Works once, for 10 minutes.
- **Song**: a search result from Spotify. Kept only temporarily.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: At least 95% of searches show results within 2 seconds while Spotify is working normally.
- **SC-002**: 20 members making the same search within 10 minutes, one after another, cause one request to Spotify.
- **SC-003**: The admin can connect Spotify in under 1 minute when already logged in to Spotify.
- **SC-004**: Every attempt by an ordinary user to manage or view the connection is refused, with nothing changed.
- **SC-005**: No Spotify credential appears in any response or log after running every acceptance scenario.

## Assumptions

**Defaults chosen without asking**

- The 10-minute limits, for saved results and connection attempts, are reasonable defaults.
- Both playback permissions are requested now, although only the playback feature uses them, so that the admin does not have to reconnect when it is built.
- One Spotify app provides both the search credentials and the admin's connection. A second one would not protect playback, because Spotify counts its quota across all of a developer's apps.
- The status is not sent through live updates. Clients ask for it when they need it.
- Spotify no longer tells apps whether an account has Premium, so an account without it can be connected. The playback feature must handle that.

**Not included**

- Queuing, playing or skipping songs, and what happens to queued songs when the admin disconnects.
- More than one admin or connected account at a time. FR-016 only keeps this possible.
- Requiring a connection before a Party can start.
- Finding a song by pasting its Spotify link, and searching for albums, artists or playlists.
- Screens. Clients must wait until typing pauses before searching, confirm before disconnecting, and show Spotify's branding and song links as its policy requires.

**Dependencies**

- Needs accounts from feature 001 and Party membership from feature 002.
- Traces to "Spotify connection" and "Song search" in `description.md`.
- These Spotify behaviors are untested, and must be checked with the prototype during planning and recorded in `RESULTS.md`: searching with the app's own credentials and a country, reading the account's name with only the playback permissions, and what Spotify returns once access has been removed.
