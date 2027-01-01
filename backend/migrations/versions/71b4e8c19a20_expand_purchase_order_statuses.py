"""Expand internal purchase order statuses, preserving existing order lines.

Revision ID: 71b4e8c19a20
Revises: 2c89a35b1f70
"""
from alembic import op
import sqlalchemy as sa

revision = "71b4e8c19a20"
down_revision = "2c89a35b1f70"
branch_labels = None
depends_on = None

OLD = "status IN ('draft', 'approved', 'in_transit', 'delivered', 'cancelled')"
NEW = "status IN ('draft', 'pending_approval', 'approved', 'ordered', 'partially_received', 'received', 'cancelled')"


def replace_status_check(expression, mappings):
    if op.get_bind().dialect.name == "postgresql":
        # PostgreSQL can alter the check in place, preserving child rows and sequences.
        op.drop_constraint(op.f("ck_purchase_orders_status"), "purchase_orders", type_="check")
        for before, after in mappings:
            op.execute(sa.text("UPDATE purchase_orders SET status = :after WHERE status = :before").bindparams(
                before=before, after=after,
            ))
        op.create_check_constraint(op.f("ck_purchase_orders_status"), "purchase_orders", expression)
        return
    # SQLite recreates the parent table for CHECK changes. Temporarily preserve
    # its child rows so foreign keys can remain enabled throughout the migration.
    op.execute("CREATE TEMPORARY TABLE saved_order_lines AS SELECT * FROM purchase_order_items")
    op.drop_table("purchase_order_items")
    with op.batch_alter_table("purchase_orders", recreate="always") as batch:
        batch.drop_constraint(op.f("ck_purchase_orders_status"), type_="check")
    for before, after in mappings:
        op.execute(sa.text("UPDATE purchase_orders SET status = :after WHERE status = :before").bindparams(
            before=before, after=after,
        ))
    with op.batch_alter_table("purchase_orders", recreate="always") as batch:
        batch.create_check_constraint(op.f("ck_purchase_orders_status"), expression)
    op.create_table(
        "purchase_order_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("purchase_order_id", sa.Integer(), nullable=False),
        sa.Column("description", sa.String(200), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 4), nullable=False),
        sa.Column("unit", sa.String(30), nullable=False),
        sa.Column("unit_price_minor", sa.Integer(), nullable=False),
        sa.CheckConstraint("quantity > 0", name=op.f("ck_purchase_order_items_quantity")),
        sa.CheckConstraint("unit_price_minor >= 0", name=op.f("ck_purchase_order_items_unit_price")),
        sa.ForeignKeyConstraint(["purchase_order_id"], ["purchase_orders.id"],
                                name=op.f("fk_purchase_order_items_purchase_order_id_purchase_orders")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_order_items")),
    )
    op.create_index("ix_purchase_order_items_purchase_order_id", "purchase_order_items", ["purchase_order_id"])
    op.execute("INSERT INTO purchase_order_items (id, purchase_order_id, description, quantity, unit, unit_price_minor) "
               "SELECT id, purchase_order_id, description, quantity, unit, unit_price_minor FROM saved_order_lines")
    op.execute("DROP TABLE saved_order_lines")


def upgrade():
    replace_status_check(NEW, [("in_transit", "ordered"), ("delivered", "received")])


def downgrade():
    # Older versions cannot distinguish pending approval or partial receipt.
    replace_status_check(OLD, [("pending_approval", "draft"), ("ordered", "in_transit"),
                               ("partially_received", "in_transit"), ("received", "delivered")])
