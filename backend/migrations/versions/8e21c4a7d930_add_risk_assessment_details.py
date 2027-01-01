"""Store explanations for rule-based risk assessments.

Revision ID: 8e21c4a7d930
Revises: 71b4e8c19a20
"""
from alembic import op
import sqlalchemy as sa

revision = "8e21c4a7d930"
down_revision = "71b4e8c19a20"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("risk_assessments", sa.Column("details", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("risk_assessments", "details")
