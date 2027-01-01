from datetime import date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import configure_mappers

from app.models import (
    AuditEvent, Bom, BomItem, LoginSession, Membership, Notification,
    PurchaseOrder, PurchaseOrderItem, Quotation, QuotationItem,
    RiskAssessment, Supplier, User, Workspace,
)


@pytest.fixture
def graph(db):
    user = User(name="Demo User", email="demo@example.test", password_hash="test-hash")
    workspace = Workspace(name="Demo workspace")
    other_workspace = Workspace(name="Other workspace")
    db.add_all([user, workspace, other_workspace])
    db.flush()
    supplier = Supplier(workspace=workspace, name="Atlas Demo", category="Steel", lead_days=12, score=96)
    other_supplier = Supplier(workspace=other_workspace, name="Other Demo", category="Parts")
    bom = Bom(workspace=workspace, created_by=user.id, name="Demo BOM")
    db.add_all([supplier, other_supplier, bom])
    db.flush()
    material = BomItem(bom=bom, name="Bracket", quantity=Decimal("12"), unit="pcs")
    db.add(material)
    db.flush()
    quote = Quotation(
        workspace=workspace, supplier=supplier, bom=bom, reference="QT-001",
        date=date(2026, 6, 1), status="accepted", currency="USD",
    )
    db.add(quote)
    db.flush()
    line = QuotationItem(
        quotation=quote, bom_id=bom.id, bom_item=material,
        description="Bracket", quantity=Decimal("12"), unit_price_minor=250,
    )
    db.add(line)
    db.commit()
    return user, workspace, other_workspace, supplier, other_supplier, bom, material, quote


def test_full_relationship_graph(db, graph):
    user, workspace, _, supplier, _, bom, material, quote = graph
    configure_mappers()
    with db.no_autoflush:
        db.add_all([
            Membership(user=user, workspace=workspace, role="buyer"),
            LoginSession(user=user, token_hash="test-token-hash", expires_at=datetime(2030, 1, 1)),
            RiskAssessment(supplier=supplier, rule_code="lead_time", level="low", reason="12 days"),
            Notification(user=user, workspace=workspace, message="Demo notice"),
            AuditEvent(user=user, workspace=workspace, action="created", entity_type="quotation", entity_id=str(quote.id)),
        ])
    order = PurchaseOrder(
        workspace=workspace, quotation=quote, supplier_id=supplier.id, reference="PO-001",
        date=date(2026, 6, 2), currency="USD",
    )
    db.add(order)
    db.flush()
    db.add(PurchaseOrderItem(purchase_order=order, description="Bracket", quantity=Decimal("12"), unit_price_minor=250))
    db.commit()
    db.expire_all()
    assert user.memberships[0].workspace == workspace
    assert len(user.sessions) == 1
    assert supplier.quotations[0] == quote
    assert supplier.risks[0].level == "low"
    assert bom.items[0] == material
    assert quote.items[0].bom_item == material
    assert quote.purchase_order == order
    assert order.items[0].unit_price_minor == 250
    assert order.supplier == supplier
    assert db.execute(text("PRAGMA foreign_keys")).scalar_one() == 1


def test_quote_cannot_reference_other_workspace_supplier(db, graph):
    _, workspace, _, _, other_supplier, _, _, _ = graph
    db.add(Quotation(workspace_id=workspace.id, supplier_id=other_supplier.id, reference="QT-BAD", date=date(2026, 6, 1)))
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_quote_cannot_reference_other_workspace_bom(db, graph):
    user, _, other_workspace, supplier, _, _, _, _ = graph
    other_bom = Bom(workspace=other_workspace, created_by=user.id, name="Other BOM")
    db.add(other_bom)
    db.flush()
    db.add(Quotation(workspace_id=supplier.workspace_id, supplier_id=supplier.id, bom_id=other_bom.id, reference="QT-BAD", date=date(2026, 6, 1)))
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_quote_item_cannot_link_to_different_bom(db, graph):
    user, workspace, _, _, _, _, _, quote = graph
    other_bom = Bom(workspace=workspace, created_by=user.id, name="Second BOM")
    db.add(other_bom)
    db.flush()
    other_item = BomItem(bom=other_bom, name="Other", quantity=1)
    db.add(other_item)
    db.flush()
    db.add(QuotationItem(quotation=quote, bom_id=other_bom.id, bom_item_id=other_item.id, description="Other", quantity=1, unit_price_minor=100))
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_order_requires_matching_supplier_and_unique_quote(db, graph):
    _, workspace, _, supplier, other_supplier, _, _, quote = graph
    db.add(PurchaseOrder(workspace_id=workspace.id, supplier_id=other_supplier.id, quotation_id=quote.id, reference="PO-BAD", date=date(2026, 6, 2)))
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


@pytest.mark.parametrize("field,value", [("score", 101), ("score", -1), ("lead_days", -1), ("status", "invalid")])
def test_supplier_checks(db, graph, field, value):
    supplier = graph[3]
    setattr(supplier, field, value)
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_quantity_price_and_membership_checks(db, graph):
    user, workspace, _, _, _, bom, _, quote = graph
    for invalid in [
        BomItem(bom_id=bom.id, name="Invalid", quantity=0),
        QuotationItem(quotation_id=quote.id, description="Invalid", quantity=1, unit_price_minor=-1),
        Membership(user_id=user.id, workspace_id=workspace.id, role="owner"),
    ]:
        db.add(invalid)
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()


def test_duplicate_order_is_rejected(db, graph):
    _, workspace, _, supplier, _, _, _, quote = graph
    values = dict(workspace_id=workspace.id, supplier_id=supplier.id, quotation_id=quote.id, date=date(2026, 6, 2))
    db.add(PurchaseOrder(**values, reference="PO-001"))
    db.flush()
    db.add(PurchaseOrder(**values, reference="PO-002"))
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_optional_valid_until_and_bom_are_nullable(test_engine):
    columns = {c["name"]: c for c in inspect(test_engine).get_columns("quotations")}
    assert columns["valid_until"]["nullable"]
    assert columns["bom_id"]["nullable"]
