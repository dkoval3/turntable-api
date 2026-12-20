# Feature Specification: User Accounts

**Feature Branch**: `001-user-accounts` (not created yet, as `turntable-api` is not a git repository)

**Created**: 2026-12-19

**Status**: Draft

**Input**: User description: "I want to start with user accounts, as described in the Accounts section of ../turntable-spec/description.md: creating an account with a single-use token, and logging in and out. Connecting Spotify is not included."

## Clarifications

### Session 2026-12-19

- Q: What do people log in with? → A: Username and password. Email is also required at sign-up, so that password reset can be added later.
- Q: How are account creation tokens issued? → A: The owner runs a command on the server.
- Q: How does the admin account come to exist? → A: The owner runs a command on the server.
- Q: What happens when someone forgets their password? → A: Password reset is not part of this feature.
- Q: How long does a login last? → A: 30 days since it was last used (configurable).
- Q: What name do other people see? → A: A display name, separate from the username.
- Q: What does logging out affect? → A: Only the device used to log out.
- Q: Is password guessing limited? → A: Yes. After 5 failed attempts, logins for that username are blocked for 15 minutes. Both numbers are configurable.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Create an account with a token (Priority: P1)

The owner issues a token and sends it to a friend. The friend signs up with the token, a username, an email address, a display name and a password, and is then logged in.

**Why this priority**: Nobody can use Turntable without an account, and tokens are how the owner controls who gets one.

**Independent Test**: Issue a token, sign up with it, and confirm that the account exists and the new user is logged in. Then try to use the same token again and confirm that it is rejected.

**Acceptance Scenarios**:

1. **Given** an unused token, **When** a person signs up with it and valid details, **Then** an ordinary (non-admin) account is created, the token becomes used, and the person is logged in.
2. **Given** no token, **When** a person tries to sign up, **Then** the attempt fails with 401 and no account is created.
3. **Given** a token that was never issued, **When** a person tries to sign up with it, **Then** the attempt fails with 401 and no account is created.
4. **Given** a token that has already been used, **When** another person tries to sign up with it, **Then** the attempt fails with 401 and no account is created.
5. **Given** one unused token, **When** two people sign up with it at the same time, **Then** exactly one account is created and the other attempt fails with 401.
6. **Given** an unused token, **When** a person signs up with a username or email address that is already taken, or with invalid details, **Then** the attempt fails, they are told what to fix, and the token can still be used.
7. **Given** a token issued a year ago and never used, **When** a person signs up with it, **Then** it works.

---

### User Story 2 - Log in (Priority: P2)

A person with an account logs in with their username and password from any device, and stays logged in between Parties.

**Why this priority**: Signing up already logs a person in on one device, so logging in matters next, when they switch devices or their login lapses.

**Independent Test**: With an existing account, log in, view that account's own details, and confirm that wrong credentials are rejected.

**Acceptance Scenarios**:

1. **Given** an existing account, **When** its user logs in with the right username and password, **Then** they are logged in and can view their own account details.
2. **Given** an existing account, **When** someone logs in with the wrong password, **Then** the attempt fails with 401.
3. **Given** a username that does not exist, **When** someone tries to log in with it, **Then** the attempt fails with the same response as a wrong password.
4. **Given** a user logged in on a laptop, **When** they also log in on a phone, **Then** both devices are logged in.
5. **Given** a login last used 29 days ago, **When** the user returns, **Then** they are still logged in and the 30 days start again.
6. **Given** a login last used more than 30 days ago, **When** the user returns, **Then** they are treated as logged out and must log in again.
7. **Given** 5 failed logins in a row for a username, **When** anyone tries to log in with it in the next 15 minutes, even with the right password, **Then** the attempt is refused and they are told to try again later.
8. **Given** a username blocked by failed logins, **When** 15 minutes have passed since the block began, **Then** its user can log in with the right password.
9. **Given** 4 failed logins in a row, **When** the user logs in with the right password, **Then** they are logged in and the count returns to zero.

---

### User Story 3 - Log out (Priority: P3)

A logged-in user logs out on the device they are using.

**Why this priority**: It matters mainly on shared or borrowed devices. The app is usable without it.

**Independent Test**: Log in on two devices, log out on one, and confirm that only that one loses access.

**Acceptance Scenarios**:

1. **Given** a logged-in user, **When** they log out, **Then** that login stops working immediately, even if someone kept a copy of it.
2. **Given** a user logged in on two devices, **When** they log out on one, **Then** the other stays logged in.
3. **Given** someone who is not logged in, **When** they try to view account details, **Then** the attempt fails with 401.

---

### User Story 4 - Set up the admin account (Priority: P4)

The owner runs a command on the server to create the one admin account, then logs in like anyone else.

**Why this priority**: Nothing in this feature needs an admin, because tokens are issued by command. The Parties feature will need one.

**Independent Test**: Run the command on a system with no admin, log in to the new account, and confirm that it is identified as the admin. Run the command again and confirm that it refuses.

**Acceptance Scenarios**:

1. **Given** no admin account, **When** the owner runs the setup command with valid details, **Then** the admin account is created without a token, and the owner can log in to it.
2. **Given** an existing admin account, **When** the setup command is run again, **Then** it refuses, explains why, and changes nothing.
3. **Given** any sign-up request, **When** it includes an attempt to become an admin, **Then** no admin account is created.

### Edge Cases

- **Several problems at once**: the token is checked first. Without a valid token, the response is 401 and says nothing about whether a username or email address is taken.
- **Same username or email address, different tokens, same moment**: only one account is created. The other person's token stays usable.
- **Failure partway through sign-up**: either the account exists and the token is used, or neither is true.
- **Sign-up succeeds but the response is lost**: trying again fails with 401 because the token is used. The person can log in with the details they chose.
- **Names differing only by capitals**: `Dane` and `dane` are the same username, both at sign-up and at login. Email addresses work the same way.
- **Duplicate display names**: allowed. Usernames tell the accounts apart.
- **Spaces around a pasted token**: ignored.
- **Blocked while logged in elsewhere**: failed logins do not affect devices that are already logged in.
- **Failed logins for a username that does not exist**: blocked in the same way, so that a block does not reveal which usernames exist.
- **Several wrong guesses at the same moment**: each one counts, so sending them together does not get around the limit.
- **Logging out twice, or after the login has lapsed**: has no further effect, and the user is still logged out.

## Requirements *(mandatory)*

### Functional Requirements

**Tokens**

- **FR-001**: The owner MUST be able to issue an account creation token with a command on the server. Each run MUST issue one new token and show it to the owner.
- **FR-002**: Tokens MUST be impractical to guess.
- **FR-003**: Each token MUST create at most one account, including when several sign-ups use it at the same time.
- **FR-004**: Unused tokens MUST NOT expire.
- **FR-005**: Tokens MUST NOT be issued through the API.

**Signing up**

- **FR-006**: Signing up MUST require a token, username, email address, display name and password.
- **FR-007**: Signing up with a missing, unknown or used token MUST fail with 401, whatever else is wrong with the request.
- **FR-008**: A failed sign-up MUST NOT create an account or use up the token.
- **FR-009**: When the token is valid but other details are not, the response MUST identify each invalid detail. A taken username or email address MUST be identified too.
- **FR-010**: Usernames MUST be unique ignoring capitals, 3 to 30 characters long, and contain only unaccented letters (a–z), digits, underscores and hyphens.
- **FR-011**: Email addresses MUST have a valid format and be unique ignoring capitals.
- **FR-012**: Display names MUST be 1 to 50 characters long after removing surrounding spaces. They need not be unique.
- **FR-013**: Passwords MUST be 8 to 128 characters long, with no rules about which characters they contain.
- **FR-014**: A successful sign-up MUST log the new user in.

**Logging in and out**

- **FR-015**: Users MUST be able to log in with their username and password.
- **FR-016**: A failed login MUST return 401 and MUST NOT reveal whether the username exists.
- **FR-017**: Users MUST be able to stay logged in on several devices at once.
- **FR-018**: A login MUST end once it has gone 30 days without being used. Each use MUST restart the 30 days. The number of days MUST be configurable.
- **FR-019**: Logging out MUST immediately end the login on that device and leave the user's other logins working.
- **FR-020**: Logged-in users MUST be able to view their own username, email address, display name, and whether they are the admin.
- **FR-021**: Apart from signing up and logging in, actions on an account MUST require a current login. Without one, they MUST fail with 401, except that logging out again MUST be harmless.
- **FR-022**: After 5 failed logins in a row for the same username, ignoring capitals, the system MUST refuse all logins for that username for 15 minutes and tell the person to try again later. It MUST then start counting again from zero. The limit of 5 and the 15 minutes MUST each be configurable.
- **FR-023**: A successful login MUST reset the count of failed logins for that username.
- **FR-024**: The limit MUST apply equally to usernames that do not exist, MUST count simultaneous attempts, and MUST NOT affect devices that are already logged in.

**Admin account**

- **FR-025**: The owner MUST be able to create the admin account with a command on the server. It MUST require the same details as signing up, except the token, and apply the same rules to them.
- **FR-026**: The command MUST refuse to create a second admin account.
- **FR-027**: It MUST NOT be possible to create an admin account, or become the admin, through the API.

**Privacy**

- **FR-028**: Passwords MUST NOT be stored in a readable form, logged, or included in any response.
- **FR-029**: Tokens and login credentials MUST NOT be logged. A login credential MUST only be sent to the user it belongs to.
- **FR-030**: A user's email address MUST NOT be shown to other users.

### Key Entities

- **Account**: a person who can use Turntable. Has a username, email address, display name, protected password, creation time, and whether it is the admin. At most one account is the admin.
- **Account creation token**: permission to create one account. Is either unused or used, and records which account used it.
- **Login**: one account being logged in on one device. Records when it was last used, and ends by logging out or after 30 days without use. An account can have several.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A person who has received a token can create an account and be logged in within 2 minutes.
- **SC-002**: The owner can issue a token in under 30 seconds.
- **SC-003**: In 100 trials of 10 simultaneous sign-ups with the same token, every trial creates exactly one account.
- **SC-004**: Every sign-up attempt without a valid token is rejected, with no account created.
- **SC-005**: With the default settings, someone who uses Turntable at least once every 30 days never has to log in again on the same device, unless they log out.
- **SC-006**: After logging out, the very next attempt to use that login is rejected.
- **SC-007**: With the default settings, no more than 5 wrong passwords in a row can be tried against a username before it is blocked for 15 minutes.
- **SC-008**: No password, token or login credential appears in the logs after running every acceptance scenario.

## Assumptions

**Defaults chosen without asking**

- Signing up logs the person in, so they do not have to enter the same details twice.
- The length and character limits in FR-010, FR-012 and FR-013 are reasonable defaults rather than requests from the owner.
- The block on failed logins is temporary because there is no password reset to unlock an account. Someone who knows a username could block its logins on purpose, which is acceptable for a group of friends.
- Each email address belongs to one account, so that a future password reset is unambiguous.
- Email addresses are not verified, so a typo would go unnoticed. A future password reset must take this into account.
- The owner sends tokens to friends outside the app, such as by text message.

**Not included**

- Connecting Spotify.
- Password reset by any method, and changing a password. Until one is added, someone who forgets their password needs a new token and a new account with a different username and email address.
- Changing a username, email address or display name, and deleting an account.
- Listing or cancelling issued tokens.
- Sending email.
- Sign-up and login screens, which belong to the web app and iOS client.

**Dependencies**

- This feature traces to "Account Management" in `description.md`, which lists account creation and logging in and out. The owner decided that the details belong in this spec.
