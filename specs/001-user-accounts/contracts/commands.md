# Server Commands: User Accounts

Run from the repository root with the virtual environment active and `DATABASE_URL` set. Both exit with 0 on success and 1 on failure, with errors on standard error.

## `python -m app.cli create-token`

Issues one account creation token and prints only the token, so it can be copied or piped.

```text
9f2c4e0b7a6d41538c1f0e9d2b7a6c55
```

The token cannot be shown again, as only its hash is stored. If it is lost, issue another.

## `python -m app.cli create-admin`

Creates the one admin account. It asks for username, email, display name and password (hidden, entered twice). None of these can be given as arguments.

| Situation | Result |
|---|---|
| No admin yet, details valid | Creates the account and prints `Created admin account "dane"` |
| An admin already exists | Refuses before asking anything. Changes nothing |
| Details invalid or taken, or the passwords differ | Lists the problems. Changes nothing |

The same validation rules apply as for sign-up (see [data-model.md](../data-model.md#accounts)). This command does not log anyone in.
