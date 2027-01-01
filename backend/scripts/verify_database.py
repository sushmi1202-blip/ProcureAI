"""Read-only checks for the default local demo SQLite database."""
import json
import sqlite3
from collections import Counter
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

BACKEND = Path(__file__).resolve().parents[1]
DATABASE = BACKEND / "data" / "procureai.db"


def verify():
    if not DATABASE.is_file():
        raise FileNotFoundError("Default demo database does not exist")
    expected = ScriptDirectory.from_config(Config(str(BACKEND / "alembic.ini"))).get_current_head()
    with sqlite3.connect(DATABASE.as_uri() + "?mode=ro", uri=True) as db:
        db.execute("PRAGMA query_only=ON")
        revision = db.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        integrity = db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        foreign_key_errors = len(db.execute("PRAGMA foreign_key_check").fetchall())
        counts = {table: db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] for table in
                  ("workspaces", "suppliers", "boms", "bom_items", "quotations", "quotation_items",
                   "purchase_orders", "purchase_order_items", "risk_assessments")}
        duplicates = sum(db.execute(query).fetchone()[0] for query in (
            "SELECT count(*) FROM (SELECT workspace_id, lower(trim(name)) FROM suppliers GROUP BY 1,2 HAVING count(*) > 1)",
            "SELECT count(*) FROM (SELECT workspace_id, reference FROM quotations GROUP BY 1,2 HAVING count(*) > 1)",
            "SELECT count(*) FROM (SELECT quotation_id FROM purchase_orders GROUP BY 1 HAVING count(*) > 1)",
            "SELECT count(*) FROM (SELECT workspace_id, reference FROM purchase_orders GROUP BY 1,2 HAVING count(*) > 1)",
        ))
        invalid_prices = sum(db.execute(f"SELECT count(*) FROM {table} WHERE typeof(unit_price_minor) != 'integer' OR unit_price_minor < 0").fetchone()[0]
                             for table in ("quotation_items", "purchase_order_items"))
        mismatched_snapshots = 0
        for order_id, quote_id in db.execute("SELECT id, quotation_id FROM purchase_orders"):
            quoted = Counter(db.execute("SELECT description, CAST(quantity AS TEXT), unit, unit_price_minor FROM quotation_items WHERE quotation_id=?", (quote_id,)))
            ordered = Counter(db.execute("SELECT description, CAST(quantity AS TEXT), unit, unit_price_minor FROM purchase_order_items WHERE purchase_order_id=?", (order_id,)))
            mismatched_snapshots += quoted != ordered
    result = dict(migration_at_head=revision == expected, integrity_ok=integrity,
                  foreign_key_errors=foreign_key_errors, duplicate_groups=duplicates,
                  invalid_prices=invalid_prices, mismatched_order_snapshots=mismatched_snapshots, counts=counts)
    return result


if __name__ == "__main__":
    result = verify()
    print(json.dumps(result, indent=2))
    if not result["migration_at_head"] or not result["integrity_ok"] or any(
        result[k] for k in ("foreign_key_errors", "duplicate_groups", "invalid_prices", "mismatched_order_snapshots")
    ):
        raise SystemExit(1)
