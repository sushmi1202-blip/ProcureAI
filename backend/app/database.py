from collections.abc import Generator

from sqlalchemy import MetaData, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import DEFAULT_DATABASE, settings


class Base(DeclarativeBase):
    """Shared base for all database tables."""

    metadata = MetaData(naming_convention={
        "ix": "ix_%(column_0_label)s",
        "uq": "uq_%(table_name)s_%(column_0_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    })


if settings.database_url == f"sqlite:///{DEFAULT_DATABASE.as_posix()}":
    DEFAULT_DATABASE.parent.mkdir(parents=True, exist_ok=True)

def enable_sqlite_foreign_keys(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def create_database_engine(url: str):
    parsed = make_url(url)
    if parsed.drivername in ("postgres", "postgresql"):
        parsed = parsed.set(drivername="postgresql+psycopg")
    is_sqlite = parsed.get_backend_name() == "sqlite"
    options = {}
    if parsed.get_backend_name() == "postgresql":
        # Avoid long-lived connections and prepared statements with Neon pooling.
        if settings.environment == "production" and "sslmode" not in parsed.query:
            parsed = parsed.update_query_dict({"sslmode": "require"})
        options = {"pool_size": 3, "max_overflow": 2, "pool_recycle": 300,
                   "connect_args": {"connect_timeout": 15, "prepare_threshold": None}}
    elif is_sqlite:
        options = {"connect_args": {"check_same_thread": False}}
    db_engine = create_engine(
        parsed,
        pool_pre_ping=True,
        hide_parameters=True,
        **options,
    )
    if is_sqlite:
        event.listen(db_engine, "connect", enable_sqlite_foreign_keys)
    return db_engine


engine = create_database_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """Open a database session for one request and close it afterward."""
    with SessionLocal() as session:
        yield session
