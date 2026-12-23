from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base


class Sale(Base):
    """Строка выгрузки продаж: «Дата», «Менеджер», «Выручка», «Затраты», «Заказы», «Заявки»."""

    __tablename__ = "sales"
    __table_args__ = (
        CheckConstraint("revenue >= 0", name="revenue_nonneg"),
        CheckConstraint("cost >= 0", name="cost_nonneg"),
        CheckConstraint("orders_count >= 0", name="orders_nonneg"),
        CheckConstraint("leads_count >= orders_count", name="leads_ge_orders"),
        # индекс по дате и менеджеру для быстрых агрегатов KPI
        Index("idx_sales_date_manager", "sale_date", "manager_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    sale_date: Mapped[date] = mapped_column(Date, nullable=False)
    revenue: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    cost: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    orders_count: Mapped[int] = mapped_column(nullable=False, default=0)
    leads_count: Mapped[int] = mapped_column(nullable=False, default=0)
    manager_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    upload_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("upload_logs.id"), index=True
    )

    manager: Mapped["User"] = relationship(back_populates="sales")
    upload: Mapped[Optional["UploadLog"]] = relationship(back_populates="sales")

    def __repr__(self) -> str:
        return f"Sale(id={self.id!r}, date={self.sale_date!r}, revenue={self.revenue!r})"
