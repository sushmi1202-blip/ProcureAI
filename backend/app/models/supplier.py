from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.common import TimestampMixin, allowed_values


class Supplier(TimestampMixin, Base):
    __tablename__ = "suppliers"
    __table_args__ = (
        UniqueConstraint("id", "workspace_id", name="uq_suppliers_id_workspace"),
        UniqueConstraint("workspace_id", "name", name="uq_suppliers_workspace_name"),
        CheckConstraint("lead_days IS NULL OR lead_days >= 0", name="lead_days"),
        CheckConstraint("score IS NULL OR (score >= 0 AND score <= 100)", name="score"),
        allowed_values("status", ("active", "inactive"), "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(120))
    lead_days: Mapped[int | None]
    score: Mapped[int | None]
    status: Mapped[str] = mapped_column(String(20), default="active")
    workspace = relationship("Workspace", back_populates="suppliers")
    quotations = relationship("Quotation", primaryjoin="Supplier.id == Quotation.supplier_id", foreign_keys="Quotation.supplier_id", back_populates="supplier", passive_deletes="all")
    risks = relationship("RiskAssessment", back_populates="supplier", passive_deletes="all")
