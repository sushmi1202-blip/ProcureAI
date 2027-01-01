from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.common import TimestampMixin


class Workspace(TimestampMixin, Base):
    __tablename__ = "workspaces"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    memberships = relationship("Membership", back_populates="workspace", passive_deletes="all")
    suppliers = relationship("Supplier", back_populates="workspace", passive_deletes="all")
    boms = relationship("Bom", back_populates="workspace", passive_deletes="all")
    quotations = relationship("Quotation", back_populates="workspace", passive_deletes="all")
    purchase_orders = relationship("PurchaseOrder", back_populates="workspace", passive_deletes="all")
