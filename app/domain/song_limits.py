"""How many songs a user may queue in each time window."""


def song_limit(individual: int | None, default: int) -> int:
    """The limit that applies to a user: their own if they have one, or the Party's default."""
    # Not "individual or default", because 0 is a real limit.
    return default if individual is None else individual
