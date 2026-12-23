from time import sleep

from alembic import context
from sqlalchemy import create_engine, pool
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import OperationalError

from app.config import database_url
from app.repositories.analysis import Base


def connect_for_migration(engine: Engine) -> Connection:
    # Compose can restart the API before the MySQL server accepts connections.
    for _ in range(15):
        try:
            return engine.connect()
        except OperationalError as error:
            if engine.dialect.name != "mysql" or error.orig.args[0] != 2003:
                raise
            sleep(2)
    return engine.connect()


if context.is_offline_mode():
    context.configure(url=database_url(), target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(database_url(), poolclass=pool.NullPool)
    try:
        with connect_for_migration(engine) as connection:
            context.configure(connection=connection, target_metadata=Base.metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()
