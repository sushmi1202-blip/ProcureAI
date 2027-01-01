"""Create fictional procurement records. Safe to rerun in development."""

import secrets
from collections import Counter
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.models import (
    Bom, BomItem, Membership, PurchaseOrder, PurchaseOrderItem, Quotation,
    QuotationItem, RiskAssessment, Supplier, User, Workspace,
)
from app.services.auth_service import hash_password


WORKSPACE_NAME = "ProcureAI Demo"
SEED_EMAIL = "seed@procureai.example"

SUPPLIERS = (
    ("Atlas Industrial Co.", "Steel components", 12, 96, "low", "Stable fictional delivery history."),
    ("Northstar Metals", "Raw materials", 16, 91, "low", "Fictional assessment indicates consistent quality."),
    ("Meridian Supply", "Electrical parts", 21, 84, "medium", "Fictional lead times warrant monitoring."),
    ("Summit Components", "Machined parts", 28, 72, "high", "Fictional lead time and performance indicate elevated risk."),
    ("Cobalt Fasteners", "Fasteners", 14, 88, "low", "Fictional delivery history is stable."),
)

# Each item is (name, quantity, unit).
BOMS = (
    ("Demo Assembly BOM", "demo-assembly.csv", (
        ("Steel mounting brackets", 100, "pcs"),
        ("Hex head fasteners", 500, "pcs"),
        ("Industrial relay modules", 40, "pcs"),
    )),
    ("Demo Fabrication BOM", "demo-fabrication.csv", (
        ("Cold rolled steel sheets", 250, "pcs"),
        ("CNC machined housings", 50, "pcs"),
    )),
)

# Reference, supplier index, BOM index, item index, unit price in cents, date, status.
QUOTATIONS = (
    ("QT-2048", 0, 0, 0, 18400, date(2026, 6, 24), "accepted"),
    ("QT-2047", 1, 1, 0, 13100, date(2026, 6, 23), "accepted"),
    ("QT-2046", 2, 0, 2, 31500, date(2026, 6, 21), "under_review"),
    ("QT-2045", 3, 1, 1, 43800, date(2026, 6, 19), "received"),
    ("QT-2044", 4, 0, 1, 1720, date(2026, 6, 17), "accepted"),
)

# Order reference, quotation reference, date, status.
ORDERS = (
    ("PO-1086", "QT-2048", date(2026, 6, 26), "approved"),
    ("PO-1085", "QT-2047", date(2026, 6, 22), "ordered"),
    ("PO-1084", "QT-2044", date(2026, 6, 18), "received"),
)


class SeedConflict(ValueError):
    """An existing record conflicts with a demo record's identity."""


def find_one(db: Session, model, **filters):
    rows = db.scalars(select(model).filter_by(**filters)).all()
    if len(rows) > 1:
        raise SeedConflict(f"Multiple {model.__name__} records match {filters}.")
    return rows[0] if rows else None


def require_match(condition: bool, label: str):
    if not condition:
        raise SeedConflict(f"Existing {label} has conflicting relationships. No changes were saved.")


def seed_demo_data(session_factory=SessionLocal, *, allow_production_demo: bool = False) -> dict[str, int]:
    if settings.environment != "development" and not allow_production_demo:
        raise RuntimeError("Demo data seeding is disabled outside development.")

    created = Counter()
    with session_factory.begin() as db:
        # Serialize SQLite seed runs so two runs cannot create the same named BOM.
        if db.bind.dialect.name == "sqlite":
            db.execute(text("BEGIN IMMEDIATE"))

        def add(record):
            db.add(record)
            db.flush()
            created[record.__tablename__] += 1
            return record

        workspace = find_one(db, Workspace, name=WORKSPACE_NAME)
        if workspace is None:
            workspace = add(Workspace(name=WORKSPACE_NAME))

        # Prefer the existing demo admin when available. Otherwise use a disabled
        # attribution account with a random, discarded password.
        creator = None
        admin = find_one(db, User, email="admin@procureai.example")
        if admin is not None:
            membership = db.get(Membership, (admin.id, workspace.id))
            if membership and membership.role == "admin" and admin.active:
                creator = admin
        if creator is None:
            creator = find_one(db, User, email=SEED_EMAIL)
            if creator is None:
                creator = add(User(
                    name="Demo Data Seeder", email=SEED_EMAIL, active=False,
                    password_hash=hash_password(secrets.token_urlsafe(48)),
                ))
            require_match(not creator.active and creator.name == "Demo Data Seeder", "seed identity")

        suppliers = []
        for name, category, lead_days, score, level, reason in SUPPLIERS:
            supplier = find_one(db, Supplier, workspace_id=workspace.id, name=name)
            if supplier is None:
                supplier = add(Supplier(
                    workspace_id=workspace.id, name=name, category=category,
                    lead_days=lead_days, score=score, status="active",
                ))
            suppliers.append(supplier)
            risk = find_one(db, RiskAssessment, supplier_id=supplier.id, rule_code="demo_summary")
            if risk is None:
                add(RiskAssessment(
                    supplier_id=supplier.id, rule_code="demo_summary", level=level,
                    reason=reason, assessed_at=datetime(2026, 6, 25, tzinfo=timezone.utc),
                ))

        boms = []
        for name, filename, items in BOMS:
            bom = find_one(db, Bom, workspace_id=workspace.id, name=name)
            if bom is None:
                bom = add(Bom(workspace_id=workspace.id, created_by=creator.id, name=name, filename=filename))
            else:
                require_match(bom.filename == filename, f"BOM {name}")
            lines = []
            for item_name, quantity, unit in items:
                item = find_one(db, BomItem, bom_id=bom.id, name=item_name)
                if item is None:
                    item = add(BomItem(bom_id=bom.id, name=item_name, quantity=Decimal(quantity), unit=unit))
                lines.append(item)
            boms.append((bom, lines))

        quotes = {}
        quote_lines = {}
        for reference, supplier_index, bom_index, item_index, price, quote_date, status in QUOTATIONS:
            supplier = suppliers[supplier_index]
            bom, items = boms[bom_index]
            item = items[item_index]
            quote = find_one(db, Quotation, workspace_id=workspace.id, reference=reference)
            if quote is None:
                quote = add(Quotation(
                    workspace_id=workspace.id, supplier_id=supplier.id, bom_id=bom.id,
                    reference=reference, currency="USD", date=quote_date, status=status,
                ))
            else:
                require_match(
                    quote.supplier_id == supplier.id and quote.bom_id == bom.id and quote.currency == "USD",
                    f"quotation {reference}",
                )
            line = find_one(db, QuotationItem, quotation_id=quote.id, bom_item_id=item.id)
            if line is None:
                    line = add(QuotationItem(
                    quotation_id=quote.id, bom_id=bom.id, bom_item_id=item.id,
                    description=item.name, quantity=item.quantity, unit=item.unit, unit_price_minor=price,
                ))
            quotes[reference] = quote
            quote_lines[reference] = line

        for reference, quote_reference, order_date, status in ORDERS:
            quote = quotes[quote_reference]
            order = find_one(db, PurchaseOrder, workspace_id=workspace.id, reference=reference)
            if order is None:
                require_match(quote.status == "accepted", f"quotation {quote_reference} status")
                order = add(PurchaseOrder(
                    workspace_id=workspace.id, quotation_id=quote.id, supplier_id=quote.supplier_id,
                    reference=reference, currency=quote.currency, date=order_date, status=status,
                    approved_by=creator.id,
                ))
            else:
                require_match(
                    order.quotation_id == quote.id and order.supplier_id == quote.supplier_id
                    and order.currency == quote.currency, f"purchase order {reference}",
                )
            line = quote_lines[quote_reference]
            order_line = find_one(db, PurchaseOrderItem, purchase_order_id=order.id, description=line.description)
            if order_line is None:
                add(PurchaseOrderItem(
                    purchase_order_id=order.id, description=line.description,
                    quantity=line.quantity, unit=line.unit, unit_price_minor=line.unit_price_minor,
                ))

    return dict(created)


def main():
    try:
        created = seed_demo_data()
    except (SeedConflict, RuntimeError) as exc:
        raise SystemExit(str(exc)) from exc
    if created:
        print("Created demo records:")
        for table, count in sorted(created.items()):
            print(f"  {table}: {count}")
    else:
        print("Demo records already exist. No duplicates were created.")


if __name__ == "__main__":
    main()
