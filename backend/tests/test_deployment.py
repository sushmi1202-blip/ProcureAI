import os
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql, sqlite

from app.config import Settings
from app.database import create_database_engine
from app.models import PurchaseOrderItem, QuotationItem
from app.services.auth_service import throttle_statement

BACKEND = Path(__file__).resolve().parents[1]


def production_settings(**overrides):
    values = dict(environment="production", database_url="postgresql://example@localhost/demo?sslmode=require",
                  frontend_origins=["https://demo.netlify.app"],
                  auth_trusted_origins=["https://demo.netlify.app"])
    return Settings(_env_file=None, **(values | overrides))


def test_production_settings_require_secure_explicit_configuration():
    settings = production_settings()
    assert settings.cookie_secure and settings.effective_cookie_samesite == "none"
    for values in ({"database_url": "sqlite:///local.db"},
                   {"database_url": "postgresql://example@localhost/demo?sslmode=disable"},
                   {"frontend_origins": ["*"]}, {"frontend_origins": ["https://demo.netlify.app/"]},
                   {"auth_trusted_origins": []}, {"frontend_origins": ["http://demo.netlify.app"]}):
        with pytest.raises(ValidationError):
            production_settings(**values)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="development", cookie_samesite="none")


def test_postgres_driver_and_money_types_without_connecting():
    engine = create_database_engine("postgres://example@localhost/demo?sslmode=require")
    try:
        assert engine.dialect.name == "postgresql" and engine.dialect.driver == "psycopg"
        for model in (QuotationItem, PurchaseOrderItem):
            assert model.__table__.c.unit_price_minor.type.compile(dialect=postgresql.dialect()) == "BIGINT"
            assert model.__table__.c.unit_price_minor.type.compile(dialect=sqlite.dialect()) == "INTEGER"
    finally:
        engine.dispose()


@pytest.mark.parametrize(("name", "dialect"), [("sqlite", sqlite.dialect()), ("postgresql", postgresql.dialect())])
def test_throttle_upsert_compiles_for_both_databases(name, dialect):
    sql = str(throttle_statement(name, "test", 100, 5, 60).compile(dialect=dialect))
    assert "ON CONFLICT" in sql and "RETURNING" in sql


def test_postgres_migrations_generate_sql_offline():
    env = os.environ | {"ENVIRONMENT": "development",
                        "DATABASE_URL": "postgresql://example@localhost/demo?sslmode=require"}
    result = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head", "--sql"],
                            cwd=BACKEND, env=env, capture_output=True, text=True, check=True)
    assert "CREATE TABLE" in result.stdout
    assert "TYPE BIGINT" in result.stdout
    assert "saved_order_lines" not in result.stdout
