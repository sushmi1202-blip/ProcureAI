from datetime import date as DateType
from decimal import Decimal

from sqlalchemy import BigInteger, CheckConstraint, Date, ForeignKey, ForeignKeyConstraint, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.common import TimestampMixin, allowed_values


class Quotation(TimestampMixin, Base):
    __tablename__ = "quotations"
    __table_args__ = (
        UniqueConstraint("workspace_id", "reference", name="uq_quotations_workspace_reference"),
        UniqueConstraint("id", "workspace_id", "supplier_id", name="uq_quotations_id_workspace_supplier"),
        UniqueConstraint("id", "bom_id", name="uq_quotations_id_bom"),
        ForeignKeyConstraint(["supplier_id", "workspace_id"], ["suppliers.id", "suppliers.workspace_id"], name="fk_quotations_supplier_workspace"),
        ForeignKeyConstraint(["bom_id", "workspace_id"], ["boms.id", "boms.workspace_id"], name="fk_quotations_bom_workspace"),
        CheckConstraint("length(currency) = 3 AND currency = upper(currency)", name="currency_format"),
        CheckConstraint("valid_until IS NULL OR valid_until >= date", name="valid_until"),
        allowed_values("status", ("draft", "received", "under_review", "accepted", "rejected"), "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id"), index=True)
    supplier_id: Mapped[int] = mapped_column(index=True)
    bom_id: Mapped[int | None]
    reference: Mapped[str] = mapped_column(String(40))
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    date: Mapped[DateType] = mapped_column(Date)
    valid_until: Mapped[DateType | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    workspace = relationship("Workspace", back_populates="quotations")
    supplier = relationship("Supplier", primaryjoin="Supplier.id == Quotation.supplier_id", foreign_keys=[supplier_id], back_populates="quotations")
    bom = relationship("Bom", primaryjoin="Bom.id == Quotation.bom_id", foreign_keys="Quotation.bom_id", back_populates="quotations")
    items = relationship("QuotationItem", primaryjoin="Quotation.id == QuotationItem.quotation_id", foreign_keys="QuotationItem.quotation_id", back_populates="quotation", passive_deletes="all")
    purchase_order = relationship("PurchaseOrder", primaryjoin="Quotation.id == PurchaseOrder.quotation_id", foreign_keys="PurchaseOrder.quotation_id", back_populates="quotation", uselist=False, passive_deletes="all")


class QuotationItem(Base):
    __tablename__ = "quotation_items"
    __table_args__ = (
        ForeignKeyConstraint(["quotation_id", "bom_id"], ["quotations.id", "quotations.bom_id"], name="fk_quotation_items_quote_bom"),
        ForeignKeyConstraint(["bom_item_id", "bom_id"], ["bom_items.id", "bom_items.bom_id"], name="fk_quotation_items_item_bom"),
        CheckConstraint("(bom_item_id IS NULL AND bom_id IS NULL) OR (bom_item_id IS NOT NULL AND bom_id IS NOT NULL)", name="bom_link"),
        CheckConstraint("quantity > 0", name="quantity"),
        CheckConstraint("unit_price_minor >= 0", name="unit_price"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    quotation_id: Mapped[int] = mapped_column(ForeignKey("quotations.id"), index=True)
    bom_id: Mapped[int | None]
    bom_item_id: Mapped[int | None]
    description: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    unit: Mapped[str] = mapped_column(String(30), default="pcs")
    unit_price_minor: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"))
    quotation = relationship("Quotation", primaryjoin="Quotation.id == QuotationItem.quotation_id", foreign_keys=[quotation_id], back_populates="items")
    bom_item = relationship("BomItem", primaryjoin="BomItem.id == QuotationItem.bom_item_id", foreign_keys="QuotationItem.bom_item_id")
