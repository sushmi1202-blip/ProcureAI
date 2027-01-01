from datetime import date as DateType
from decimal import Decimal

from sqlalchemy import BigInteger, CheckConstraint, Date, ForeignKey, ForeignKeyConstraint, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.common import TimestampMixin, allowed_values


class PurchaseOrder(TimestampMixin, Base):
    __tablename__ = "purchase_orders"
    __table_args__ = (
        UniqueConstraint("workspace_id", "reference", name="uq_orders_workspace_reference"),
        UniqueConstraint("quotation_id", name="uq_orders_quotation"),
        ForeignKeyConstraint(
            ["quotation_id", "workspace_id", "supplier_id"],
            ["quotations.id", "quotations.workspace_id", "quotations.supplier_id"],
            name="fk_orders_quote_workspace_supplier",
        ),
        allowed_values("status", ("draft", "pending_approval", "approved", "ordered", "partially_received", "received", "cancelled"), "status"),
        CheckConstraint("length(currency) = 3 AND currency = upper(currency)", name="currency_format"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id"), index=True)
    quotation_id: Mapped[int]
    supplier_id: Mapped[int]
    reference: Mapped[str] = mapped_column(String(40))
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    date: Mapped[DateType] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    workspace = relationship("Workspace", back_populates="purchase_orders")
    quotation = relationship("Quotation", primaryjoin="Quotation.id == PurchaseOrder.quotation_id", foreign_keys="PurchaseOrder.quotation_id", back_populates="purchase_order")
    supplier = relationship("Supplier", primaryjoin="Supplier.id == PurchaseOrder.supplier_id", foreign_keys="PurchaseOrder.supplier_id", viewonly=True)
    approver = relationship("User")
    items = relationship("PurchaseOrderItem", back_populates="purchase_order", passive_deletes="all")


class PurchaseOrderItem(Base):
    __tablename__ = "purchase_order_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity"),
        CheckConstraint("unit_price_minor >= 0", name="unit_price"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    purchase_order_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.id"), index=True)
    description: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    unit: Mapped[str] = mapped_column(String(30), default="pcs")
    unit_price_minor: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"))
    purchase_order = relationship("PurchaseOrder", back_populates="items")
