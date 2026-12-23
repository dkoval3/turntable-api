"""Run by Alembic for each command. Connects it to our database and tables."""

from logging.config import fileConfig

from alembic import context

from app.config import Settings
from app.db import make_engine
from app.models import Base


def run_migrations() -> None:
    # Tests pass in their own database. Otherwise, use the one in the settings.
    database_url = context.config.attributes.get("database_url")
    if database_url is None:
        database_url = Settings().database_url
        if context.config.config_file_name is not None:
            fileConfig(context.config.config_file_name, disable_existing_loggers=False)

    engine = make_engine(database_url)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


run_migrations()
