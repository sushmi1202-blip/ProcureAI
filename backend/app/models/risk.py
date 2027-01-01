from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, JSON, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.common import allowed_values, utc_now


class RiskAssessment(Base):
    __tablename__ = "risk_assessments"
    __table_args__ = (
        allowed_values("level", ("low", "medium", "high", "unknown"), "level"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), index=True)
    rule_code: Mapped[str] = mapped_column(String(60))
    level: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str] = mapped_column(String(500))
    details: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    supplier = relationship("Supplier", back_populates="risks")
