"""Use 64-bit minor-unit prices on PostgreSQL.

Revision ID: b483c9d10e62
Revises: 8e21c4a7d930
"""
from alembic import op
import sqlalchemy as sa

revision = "b483c9d10e62"
down_revision = "8e21c4a7d930"
branch_labels = None
depends_on = None


def upgrade():
    # SQLite INTEGER already stores signed 64-bit values.
    if op.get_bind().dialect.name == "postgresql":
        for table in ("quotation_items", "purchase_order_items"):
            op.alter_column(table, "unit_price_minor", existing_type=sa.Integer(), type_=sa.BigInteger())


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        for table in ("quotation_items", "purchase_order_items"):
            # PostgreSQL rejects values outside the 32-bit range rather than truncating them.
            op.alter_column(table, "unit_price_minor", existing_type=sa.BigInteger(), type_=sa.Integer())
