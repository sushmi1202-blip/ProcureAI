import secrets
from decimal import Decimal

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.models import (
    Bom, BomItem, Membership, PurchaseOrder, PurchaseOrderItem, Quotation,
    QuotationItem, RiskAssessment, Supplier, User, Workspace,
)
from scripts import seed_demo_accounts
from scripts.seed_demo_data import SEED_EMAIL, SeedConflict, seed_demo_data


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def test_seed_creates_connected_fictional_records_and_is_repeatable(test_engine):
    factory = sessionmaker(bind=test_engine)
    created = seed_demo_data(factory)
    assert created == {
        "workspaces": 1, "users": 1, "suppliers": 5, "risk_assessments": 5,
        "boms": 2, "bom_items": 5, "quotations": 5, "quotation_items": 5,
        "purchase_orders": 3, "purchase_order_items": 3,
    }
    with factory.begin() as db:
        workspace = db.scalar(select(Workspace))
        assert workspace.name == "ProcureAI Demo"
        creator = db.scalar(select(User).where(User.email == SEED_EMAIL))
        assert not creator.active and creator.password_hash.startswith("$argon2id$")
        assert {s.name for s in workspace.suppliers} == {
            "Atlas Industrial Co.", "Northstar Metals", "Meridian Supply",
            "Summit Components", "Cobalt Fasteners",
        }
        assert {risk.level for s in workspace.suppliers for risk in s.risks} == {"low", "medium", "high"}
        for quote in workspace.quotations:
            assert quote.supplier.workspace_id == workspace.id
            assert quote.bom.workspace_id == workspace.id
            for line in quote.items:
                assert line.bom_item.bom_id == quote.bom_id
                assert line.quantity > 0 and line.unit_price_minor > 0
        for order in workspace.purchase_orders:
            assert order.quotation.status == "accepted"
            assert order.supplier_id == order.quotation.supplier_id
            assert order.approved_by == creator.id
            line, quoted = order.items[0], order.quotation.items[0]
            assert (line.quantity, line.unit_price_minor) == (quoted.quantity, quoted.unit_price_minor)
        atlas = db.scalar(select(Quotation).where(Quotation.reference == "QT-2048"))
        assert sum(line.quantity * line.unit_price_minor for line in atlas.items) == Decimal("1840000")
        assert db.execute(text("PRAGMA foreign_key_check")).all() == []
    assert seed_demo_data(factory) == {}
    with factory() as db:
        assert count(db, Supplier) == 5
        assert count(db, Bom) == 2 and count(db, BomItem) == 5
        assert count(db, Quotation) == 5 and count(db, QuotationItem) == 5
        assert count(db, PurchaseOrder) == 3 and count(db, PurchaseOrderItem) == 3
        assert count(db, RiskAssessment) == 5


def test_existing_demo_admin_is_used_without_changing_password(test_engine, monkeypatch):
    factory = sessionmaker(bind=test_engine)
    monkeypatch.setattr(seed_demo_accounts, "SessionLocal", factory)
    seed_demo_accounts.seed_accounts(secrets.token_urlsafe(24))
    with factory() as db:
        admin = db.scalar(select(User).where(User.email == "admin@procureai.example"))
        admin_id, password_hash = admin.id, admin.password_hash
    seed_demo_data(factory)
    with factory() as db:
        assert count(db, Workspace) == 1
        assert count(db, User) == 3
        assert all(bom.created_by == admin_id for bom in db.scalars(select(Bom)))
        assert db.get(User, admin_id).password_hash == password_hash
        assert db.get(Membership, (admin_id, db.scalar(select(Workspace.id)))).role == "admin"


def test_login_accounts_can_be_created_after_procurement_seed(test_engine, monkeypatch):
    factory = sessionmaker(bind=test_engine)
    seed_demo_data(factory)
    monkeypatch.setattr(seed_demo_accounts, "SessionLocal", factory)
    assert seed_demo_accounts.seed_accounts(secrets.token_urlsafe(24)) == 3
    with factory() as db:
        assert count(db, Workspace) == 1
        assert count(db, Supplier) == 5
        admin = db.scalar(select(User).where(User.email == "admin@procureai.example"))
        workspace = db.scalar(select(Workspace))
        assert db.get(Membership, (admin.id, workspace.id)).role == "admin"
    assert seed_demo_data(factory) == {}


def test_rerun_preserves_edits_and_repairs_missing_items(test_engine):
    factory = sessionmaker(bind=test_engine)
    seed_demo_data(factory)
    with factory.begin() as db:
        supplier = db.scalar(select(Supplier).where(Supplier.name == "Atlas Industrial Co."))
        supplier.score = 90
        risk = db.scalar(select(RiskAssessment).where(RiskAssessment.supplier_id == supplier.id))
        risk.reason = "Edited fictional assessment"
        item = db.scalar(select(BomItem).where(BomItem.name == "Hex head fasteners"))
        # Remove an unreferenced line in this isolated test database.
        # The quotation item must be removed first because it references the BOM item.
        line = db.scalar(select(QuotationItem).where(QuotationItem.bom_item_id == item.id))
        db.delete(line)
        db.flush()
        db.delete(item)
    created = seed_demo_data(factory)
    assert created == {"bom_items": 1, "quotation_items": 1}
    with factory() as db:
        supplier = db.scalar(select(Supplier).where(Supplier.name == "Atlas Industrial Co."))
        assert supplier.score == 90
        assert supplier.risks[0].reason == "Edited fictional assessment"
    assert seed_demo_data(factory) == {}


def test_conflicting_relationship_rolls_back_entire_seed(test_engine):
    factory = sessionmaker(bind=test_engine)
    seed_demo_data(factory)
    with factory.begin() as db:
        quote = db.scalar(select(Quotation).where(Quotation.reference == "QT-2048"))
        quote.currency = "EUR"
        risk = db.scalar(select(RiskAssessment).limit(1))
        db.delete(risk)
    with pytest.raises(SeedConflict, match="quotation QT-2048"):
        seed_demo_data(factory)
    with factory() as db:
        assert count(db, RiskAssessment) == 4
        assert db.scalar(select(Quotation.currency).where(Quotation.reference == "QT-2048")) == "EUR"


def test_seed_refuses_production(test_engine, monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    with pytest.raises(RuntimeError, match="disabled"):
        seed_demo_data(sessionmaker(bind=test_engine))
    with Session(test_engine) as db:
        assert count(db, Workspace) == 0


def test_ambiguous_workspace_is_not_modified(test_engine):
    factory = sessionmaker(bind=test_engine)
    with factory.begin() as db:
        db.add_all([Workspace(name="ProcureAI Demo"), Workspace(name="ProcureAI Demo")])
    with pytest.raises(SeedConflict, match="Multiple Workspace"):
        seed_demo_data(factory)
    with factory() as db:
        assert count(db, Workspace) == 2
        assert count(db, Supplier) == 0
