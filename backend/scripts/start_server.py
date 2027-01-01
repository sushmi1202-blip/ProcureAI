"""Run forward migrations under a PostgreSQL lock, then start the API."""
import os
from pathlib import Path

import uvicorn
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.database import engine


def migrate():
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    if engine.dialect.name == "postgresql":
        # Transaction-scoped locks also work through a transaction pooler.
        with engine.begin() as connection:
            connection.execute(text("SELECT pg_advisory_xact_lock(724106381)"))
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
    else:
        command.upgrade(config, "head")


if __name__ == "__main__":
    migrate()
    uvicorn.run("app.main:app", host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
