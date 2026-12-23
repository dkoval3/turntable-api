"""Server commands for the owner. Run with: python -m app.cli <command>"""

import argparse
import sys
from collections.abc import Sequence
from datetime import UTC, datetime

from app import accounts
from app.config import Settings
from app.db import make_engine, make_sessionmaker


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(required=True, metavar="command")
    commands.add_parser("create-token", help="issue a single-use account creation token")
    parser.parse_args(argv)

    engine = make_engine(Settings().database_url)
    try:
        # Prints only the token, so that it can be copied or piped.
        print(accounts.create_token(make_sessionmaker(engine), datetime.now(UTC)))
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(main())
