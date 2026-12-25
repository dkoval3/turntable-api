# Feature Specification: Party Creation and Management

**Feature Branch**: `002-party-management`

**Created**: 2026-12-22

**Status**: Draft

**Input**: User description: "Create a spec for "Party Creation/Management" as outlined in `turntable-spec/description.md`. Clarify any ambiguities with me to understand the scope of this work, before drafting the spec."

## Clarifications

### Session 2026-12-22

- Q: Which Party settings are included? → A: The Party's name, the time window for limits, the default song limit, and song limits for individual users. Other Queue Jump settings and user permissions come with their own features.
- Q: Can the admin change the time window for song limits? → A: Yes. Each Party has one rolling time window, 60 minutes by default. It applies to both song limits and Queue Jump allowances.
- Q: Are changes pushed to people's devices? → A: Yes, live updates are part of this feature.
- Q: How does the admin find people to invite? → A: By picking from a list of all users, which only the admin can see. It does not show email addresses.
- Q: Does an invited person have to do anything? → A: Yes. The invite is approval, and they join when they are ready.
- Q: Does someone who leaves need approval to come back? → A: No. Approval lasts until the Party ends, and their individual song limit is kept.
- Q: Does leaving and rejoining reset how many songs a user can queue? → A: No. Songs they queued before leaving still count toward their limit.
- Q: Can the admin remove someone from a Party? → A: Not in the MVP. It will be added eventually.
- Q: Can someone whose request was rejected ask again? → A: Yes, at any time. Each person can have only one request waiting.
- Q: Who can see who is in the Party? → A: Everyone who is in it. People who have not joined, or have left, cannot.
- Q: Is there a minimum song limit? → A: No. A limit of 0 is allowed, and means the user cannot queue songs.

### Session 2026-12-24

- Q: Can people who are not in the Party see its default song limit and time window? → A: No. The information is not sensitive, but they have no need for it.
- Q: Can the starting song limit and time window be tuned? → A: Yes, both are configuration settings, following the constitution's Configuration rules.
- Q: Do members see each other's usernames? → A: Yes, as well as display names.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Start and end a Party (Priority: P1)

The admin starts a Party by giving it a name. Other users can see that it is active. When the evening is over, the admin ends it.

**Why this priority**: Everything else in Turntable happens inside a Party.

**Independent Test**: Start a Party as the admin, confirm that another user can see its name, end it, and confirm that a new one can be started.

**Acceptance Scenarios**:

1. **Given** no active Party, **When** the admin starts one with a valid name, **Then** it becomes the active Party and the admin is a member of it.
2. **Given** no active Party and the default configuration, **When** the admin starts one without choosing a song limit or time window, **Then** its default song limit is 10 songs and its time window is 60 minutes.
3. **Given** an active Party, **When** the admin tries to start another, **Then** the attempt is refused with an explanation and the active Party is unchanged.
4. **Given** no active Party, **When** an ordinary user tries to start one, **Then** the attempt is refused and no Party is created.
5. **Given** an active Party, **When** a logged-in user who is not a member looks for a Party, **Then** they see its name and their own standing with it (for example, invited, or waiting for a decision), but not who is in it, its default song limit or its time window.
6. **Given** an active Party with members, invites and waiting requests, **When** the admin ends it, **Then** nobody is a member any more, its invites and requests no longer have any effect, and a new Party can be started.
7. **Given** an active Party, **When** an ordinary user tries to end it, **Then** the attempt is refused and the Party stays active.

---

### User Story 2 - Ask to join a Party (Priority: P2)

A user sees the active Party and asks to join. The admin approves or rejects the request.

**Why this priority**: This lets guests in without the admin having to plan ahead, so it is the shortest route to a Party with more than one person.

**Independent Test**: Ask to join as a user, approve the request as the admin, and confirm that the user is a member. Repeat with a rejection and confirm that the user is not.

**Acceptance Scenarios**:

1. **Given** an active Party and a user without approval, **When** they ask to join, **Then** the request waits for the admin and the user is not yet a member.
2. **Given** a waiting request, **When** the admin approves it, **Then** the user becomes a member straight away and can see the username and display name of everyone in the Party.
3. **Given** a waiting request, **When** the admin rejects it, **Then** the user does not become a member and can see that it was rejected.
4. **Given** a rejected request, **When** the user asks again, **Then** a new request waits for the admin.
5. **Given** a user with a waiting request, **When** they ask again, **Then** there is still only one request.
6. **Given** a waiting request, **When** an ordinary user tries to view, approve or reject it, **Then** the attempt is refused and the request keeps waiting.
7. **Given** no active Party, **When** a user asks to join, **Then** the attempt is refused and they are told that there is no active Party.

---

### User Story 3 - Invite friends (Priority: P3)

The admin picks friends from the list of users and invites them. Each friend sees the invite and joins when ready, without waiting for a decision.

**Why this priority**: It saves guests from waiting, but asking to join already gets everyone in.

**Independent Test**: Invite a user, join as that user, and confirm that they become a member with no further action by the admin.

**Acceptance Scenarios**:

1. **Given** an active Party, **When** the admin views the list of users, **Then** it shows every account's username, display name and standing with the Party, and no email addresses.
2. **Given** a user who is not a member, **When** the admin invites them, **Then** they can see the invite but are not yet a member.
3. **Given** an invited user, **When** they join, **Then** they become a member straight away.
4. **Given** a user with a waiting request, **When** the admin invites them, **Then** the request is approved and they become a member.
5. **Given** a user whose request was rejected, **When** the admin invites them, **Then** they can join.
6. **Given** a user who is already invited or a member, **When** the admin invites them again, **Then** nothing changes.
7. **Given** an ordinary user, **When** they try to list users or invite someone, **Then** the attempt is refused.

---

### User Story 4 - Leave and come back (Priority: P4)

A member leaves the Party. If they come back while it is still active, they rejoin without asking.

**Why this priority**: The Party works without it, because membership ends with the Party.

**Independent Test**: Join, leave, and confirm that they are no longer listed as a member and cannot see who is. Rejoin and confirm that no approval was needed.

**Acceptance Scenarios**:

1. **Given** a member, **When** they leave, **Then** they no longer appear in the list of members and can no longer see it.
2. **Given** someone who left the active Party, **When** they rejoin, **Then** they become a member straight away, with the same individual song limit if they had one.
3. **Given** the admin, **When** they try to leave their own Party, **Then** the attempt is refused and they are told to end the Party instead.
4. **Given** someone who left a Party that has since ended, **When** a new Party starts, **Then** they need a new invite or request to join it.

---

### User Story 5 - Configure the Party (Priority: P5)

The admin renames the Party, changes the default song limit or the time window, or gives one user a different limit from everyone else.

**Why this priority**: The defaults are enough to run a Party, and song limits only take effect once songs can be queued.

**Independent Test**: Change the name, the time window, the default limit and one user's limit, then confirm that each member sees the right name, time window and their own correct limit.

**Acceptance Scenarios**:

1. **Given** an active Party, **When** the admin renames it, **Then** any logged-in user who requests the Party gets the new name.
2. **Given** a default limit of 10, **When** the admin gives user A a limit of 15, **Then** user A's limit is 15 and everyone else's is still 10.
3. **Given** user A has an individual limit of 15, **When** the admin changes the default from 10 to 5, **Then** user A's limit is still 15 and everyone else's becomes 5.
4. **Given** user A has an individual limit, **When** the admin removes it, **Then** user A's limit is the Party's default again.
5. **Given** an active Party, **When** the admin sets the default limit or one user's limit to 0, **Then** the change is accepted, and a limit of 0 is not treated as having no limit set.
6. **Given** a time window of 60 minutes, a default limit of 10 and user A with an individual limit of 15, **When** the admin changes the window to 120 minutes, **Then** user A's limit is 15 songs per 120 minutes and everyone else's is 10 songs per 120 minutes.
7. **Given** an active Party, **When** the admin enters an empty name or one over 50 characters, a song limit that is not a whole number from 0 to 100, or a time window that is not a whole number of minutes from 1 to 1,440, **Then** the change is refused, they are told what to fix, and the old value is kept.
8. **Given** an ordinary member, **When** they try to change the name, the time window or any limit, including their own, **Then** the attempt is refused.

---

### User Story 6 - See changes as they happen (Priority: P6)

The API sends each change to the connected users who are allowed to see it, so that the admin learns of join requests, and guests learn of decisions, without having to ask.

**Why this priority**: Every action already works without it, but the admin could miss a request while a guest waits.

**Independent Test**: Connect to live updates as the admin and as a guest. Ask to join, approve the request, then end the Party, and confirm that the API sends each change to the right connections, without either one asking for it.

**Acceptance Scenarios**:

1. **Given** the admin is connected to live updates, **When** a user asks to join, **Then** the admin is sent the request.
2. **Given** a user is connected to live updates, **When** they are invited, or their request is approved or rejected, **Then** they are sent their new standing with the Party.
3. **Given** logged-in users are connected to live updates, **When** a Party starts, is renamed or ends, **Then** all of them are sent the change, whether or not they are members.
4. **Given** a member is connected to live updates, **When** the admin changes the time window or that member's song limit, including by changing the default, **Then** they are sent the new value.
5. **Given** a member is connected to live updates, **When** someone else joins or leaves the Party, **Then** they are sent the change to the list of members.
6. **Given** a user's connection was interrupted and they missed some changes, **When** they reconnect, **Then** they can get the current state, including those changes.
7. **Given** a user is connected to live updates, **When** something changes that they may not see, such as another person's request or, for a Party they are not in, its members or time window, **Then** they are not sent it.

### Edge Cases

- **Two attempts to start a Party at the same moment**: exactly one Party is started.
- **A Party ends while someone is asking to join, joining, or being approved**: nobody ends up a member of an ended Party. If the end comes first, the other action is refused.
- **A request is approved and rejected at the same moment**, for example from the admin's phone and laptop: the first decision counts and the second is refused.
- **Someone asks to join when they already have approval** (invited, or left earlier): they join straight away, and no request is created.
- **A member asks to join, or tries to join again**: nothing changes.
- **Someone leaves twice**: the second attempt has no further effect.
- **Someone tries to join with neither an invite nor approval**: the attempt is refused, and no request is created on their behalf.
- **The admin invites a user who does not exist**: the attempt is refused with an explanation.
- **The admin sets a limit for someone who has not been approved**: the attempt is refused. Limits can be set for anyone who is invited, a member, or has left.
- **A user logs out or closes the app**: they stay a member until they leave or the Party ends.
- **A login ends while a device is receiving live updates**: the updates stop.
- **The configured defaults change during a Party**: the active Party keeps its song limit and time window. The next Party uses the new defaults.
- **The server restarts during a Party**: the Party, its members, invites, requests and settings are all kept.
- **An action refers to a Party that has ended**: it is refused and does not affect the current Party.

## Requirements *(mandatory)*

### Functional Requirements

**Starting and ending**

- **FR-001**: The admin MUST be able to start a Party by giving it a name. When starting it, they MAY also choose its default song limit, its time window, or both. Any they leave out MUST use the defaults in FR-020 and FR-021.
- **FR-002**: At most one Party MUST be active at a time, including when several attempts to start one happen at once.
- **FR-003**: Starting a Party MUST make the admin a member of it.
- **FR-004**: The admin MUST be able to end the active Party. Ending it MUST end all memberships, invites and waiting requests, and MUST NOT be reversible.
- **FR-006**: Members, approvals, individual limits and settings MUST NOT carry over from one Party to the next.

**Joining**

- **FR-007**: Every logged-in user MUST be able to see whether a Party is active, its name, and their own standing with it: none, request waiting, request rejected, invited, member, or left.
- **FR-008**: A user without approval MUST be able to ask to join the active Party. Each user MUST have at most one waiting request.
- **FR-009**: The admin MUST be able to view all waiting requests, showing each person's username and display name, and approve or reject each one.
- **FR-010**: Approving a request MUST make the user a member straight away.
- **FR-011**: A user whose request was rejected MUST be able to ask again.
- **FR-012**: The admin MUST be able to invite any existing user. An invite MUST count as approval, but MUST NOT make the user a member until they join. If the user has a waiting request, inviting them MUST approve it.
- **FR-013**: The admin MUST be able to list all users with their username, display name and standing with the active Party.
- **FR-014**: A user other than the admin MUST NOT become a member without the admin's approval, given by an invite or by approving a request.

**Leaving**

- **FR-015**: Members other than the admin MUST be able to leave at any time. The admin MUST NOT be able to leave the Party, only end it.
- **FR-016**: Approval MUST last until the Party ends, so that someone who leaves can rejoin without a new invite or request.
- **FR-017**: Leaving MUST NOT remove the user's individual song limit.

**Settings**

- **FR-018**: The admin MUST be able to change the Party's name, default song limit and time window at any time while it is active.
- **FR-019**: Party names MUST be 1 to 50 characters long after removing surrounding spaces. They need not be unique.
- **FR-020**: A song limit MUST be a whole number from 0 to 100, meaning songs per time window. A limit of 0 means the user cannot queue songs. The default for a new Party MUST be configurable, within the same range, and is 10 unless configured otherwise.
- **FR-021**: Each Party MUST have one rolling time window, which is the same for every user and applies to both song limits and Queue Jump allowances. It MUST be a whole number of minutes from 1 to 1,440 (24 hours). The default for a new Party MUST be configurable, within the same range, and is 60 unless configured otherwise.
- **FR-035**: Changing a configured default MUST affect only Parties started afterwards. A Party that is already active MUST keep its values, including after the server restarts.
- **FR-022**: The admin MUST be able to set, change and remove an individual song limit for any approved user, including themselves.
- **FR-023**: A user's song limit MUST be their individual limit if they have one, and otherwise the Party's current default.
- **FR-024**: Members MUST be able to see their own song limit and the Party's time window. The admin MUST be able to see everyone's song limit, and which ones are individual.
- **FR-025**: When a name, limit or time window is invalid, the response MUST identify what is wrong, and nothing MUST change.

**Live updates**

- **FR-026**: While connected, each user MUST automatically receive every change to the Party information they are allowed to see, as defined in the table under FR-034.
- **FR-027**: After reconnecting, a device MUST be able to get the full current state, so that missed changes do not leave it out of date.
- **FR-028**: Live updates MUST require a current login, and MUST stop when that login ends.

**Permissions and privacy**

- **FR-029**: Every action in this feature MUST require a current login. Without one, it MUST fail with 401.
- **FR-030**: Only the admin MUST be able to start, end or configure a Party, list users, invite, or view and decide requests. Attempts by anyone else MUST be refused and change nothing.
- **FR-031**: Neither the list of users nor any other Party information MUST include email addresses.
- **FR-032**: Every member MUST be able to see the usernames and display names of the Party's current members. Users who are not members, including those who have left, MUST NOT be able to see them, including through live updates.
- **FR-033**: Ordinary users MUST NOT be able to see other people's requests, invites or song limits, including through live updates.
- **FR-034**: Each user MUST be shown only the Party information in this table, both when they request it and through live updates. People who are invited, waiting, rejected or have left count as not in the Party.

| Information | Not in the Party | Member | Admin |
|---|---|---|---|
| Whether a Party is active, and its name | Yes | Yes | Yes |
| Their own standing with the Party | Yes | Yes | Yes |
| Usernames and display names of current members | No | Yes | Yes |
| Time window | No | Yes | Yes |
| Their own song limit | No | Yes | Yes |
| The Party's default song limit | No | Only as their own limit, when they have no individual one | Yes |
| Other people's requests, invites and song limits | No | No | Yes |
| All users, and their standing with the Party | No | No | Yes |

### Key Entities

- **Party**: a listening session run by the admin. Has a name, a default song limit, a time window for limits, a start time and, once over, an end time. At most one is active.
- **Participation**: one user's standing with one Party. Is request waiting, request rejected, invited, member, or left. May have an individual song limit. A user has at most one per Party.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: The admin can start a Party in under 30 seconds.
- **SC-002**: A guest can go from having no approval to being a member with two API calls: the guest's request to join and the admin's approval.
- **SC-003**: With 20 users connected to live updates, at least 95% of changes reach every connection allowed to see them within 2 seconds.
- **SC-004**: In 100 trials of 10 simultaneous attempts to start a Party, every trial starts exactly one.
- **SC-005**: Every attempt to join without the admin's approval leaves the user outside the Party.
- **SC-006**: Every admin action in this feature is refused when tried by an ordinary user, with nothing changed.
- **SC-007**: After a live update connection is interrupted, the user can get the correct Party state within 5 seconds of reconnecting.
- **SC-008**: No email address belonging to another user appears in any response or live update.

## Assumptions

**Defaults chosen without asking**

- The admin takes part in their own Party as a member, and song limits apply to them too. They can raise their own limit.
- The limits on Party names (1 to 50 characters), the maximum song limit (100) and the range of the time window (1 minute to 24 hours) are reasonable defaults rather than requests from the owner.
- Every logged-in user can see the active Party's name, because they need it to ask to join.
- Approving a request makes the person a member at once, because they have already said they want to join. An invited person has not, so they choose when to join.
- A Party stays active until the admin ends it. It does not end by itself.
- A Party can be started before Spotify is connected, because connecting Spotify is a separate feature.
- About 20 people take part in a Party.

**Rules for the queue feature**

These follow from decisions made here, but cannot be tested until songs can be queued. The queue feature's spec must turn them into its own requirements and scenarios.

- When a user leaves, their pending songs stay in the queue.
- Leaving and rejoining does not change which songs count toward a user's song limit or Queue Jump allowance. For example, with a limit of 10 songs per 60 minutes, a user who queues 3 songs, leaves and rejoins straight away can queue only 7 more. Songs stop counting once they pass out of the time window, just as if the user had stayed.
- Changing the time window during a Party takes effect immediately, including for songs already queued. Shortening it can free up slots sooner, and lengthening it can make older songs count again. No queued song is removed.

**Not included**

- Queuing songs, and enforcing song limits. This feature stores the limits and the time window, and the queue feature applies them.
- Turning Queue Jumps on or off, setting Queue Jump allowances, and enforcing them. Only the time window they share with song limits is set here.
- Granting permissions to individual users.
- Connecting Spotify, and playing music.
- Removing someone from a Party. The admin will be able to do this eventually, but the MVP does not need it.
- Withdrawing an invite, declining an invite, and withdrawing a request.
- Different time windows for individual users, or separate ones for song limits and Queue Jumps.
- Viewing past Parties, or restarting an ended one.
- Notifications when the app is not open, and inviting people who do not have an account.
- Screens, which belong to the web app and iOS client. Those apps must ask "Are you sure you want to end the party?" before ending a Party, as `description.md` requires. The API ends it without asking.

**Dependencies**

- Needs accounts, logins and the admin account from feature 001.
- This feature traces to "Parties" in `description.md`. The rules for song limits come from "Song limits" there, and the shared time window also applies to "Queue Jumps".
