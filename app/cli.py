"""Server commands for the owner. Run with: python -m app.cli <command>"""

import argparse
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from getpass import getpass

from app.config import Settings
from app.db import Sessions, make_engine, make_sessionmaker
from app.domain.validation import Problem
from app.services import accounts


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(required=True, metavar="command")
    token_command = commands.add_parser(
        "create-token", help="issue a single-use account creation token"
    )
    token_command.set_defaults(run=create_token)
    admin_command = commands.add_parser(
        "create-admin", help="create the one admin account (asks for its details)"
    )
    admin_command.set_defaults(run=create_admin)
    arguments = parser.parse_args(argv)

    engine = make_engine(Settings().database_url)
    try:
        exit_code: int = arguments.run(make_sessionmaker(engine))
    finally:
        engine.dispose()
    return exit_code


def create_token(sessions: Sessions) -> int:
    # Prints only the token, so that it can be copied or piped.
    print(accounts.create_token(sessions, datetime.now(UTC)))
    return 0


def create_admin(sessions: Sessions) -> int:
    if accounts.admin_exists(sessions):
        return _refuse_second_admin()

    # Asked for here and never accepted as arguments, which the shell would save in its history.
    details = {
        "username": input("Username: "),
        "email": input("Email: "),
        "display_name": input("Display name: "),
        "password": getpass("Password: "),
    }
    if getpass("Password again: ") != details["password"]:
        different = Problem("password", "The two passwords are different")
        return _list_problems([*accounts.find_problems(sessions, details), different])

    try:
        account = accounts.create_admin(sessions, details, datetime.now(UTC))
    except accounts.AdminExistsError:
        return _refuse_second_admin()
    except accounts.InvalidDetailsError as error:
        return _list_problems(error.problems)
    print(f'Created admin account "{account.username}"')
    return 0


def _list_problems(problems: list[Problem]) -> int:
    for problem in problems:
        print(f"{problem.field}: {problem.message}", file=sys.stderr)
    return 1


def _refuse_second_admin() -> int:
    print("An admin account already exists. Nothing was changed.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
