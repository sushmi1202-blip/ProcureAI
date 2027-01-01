from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.orm import Session

from app.database import create_database_engine


BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture
def migration_config():
    return Config(str(BACKEND_DIR / "alembic.ini"))


@pytest.fixture
def test_engine(tmp_path, migration_config):
    engine = create_database_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    try:
        with engine.begin() as connection:
            migration_config.attributes["connection"] = connection
            command.upgrade(migration_config, "head")
        migration_config.attributes.pop("connection", None)
        yield engine
    finally:
        migration_config.attributes.pop("connection", None)
        engine.dispose()


@pytest.fixture
def db(test_engine):
    with Session(test_engine) as session:
        yield session
