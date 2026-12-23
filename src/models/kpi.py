from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Index, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base


class Kpi(Base):
    """Кэш KPI компании за месяц. Источник истины — таблица sales:
    строки пересчитываются после каждой загрузки (см. src/kpi_cache.py)."""

    __tablename__ = "kpi"
    __table_args__ = (
        UniqueConstraint("period", "metric_name", name="uq_kpi_period_metric"),
        Index("idx_kpi_period", "period"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    period: Mapped[str] = mapped_column(String(7), nullable=False)          # 'YYYY-MM'
    metric_name: Mapped[str] = mapped_column(
        String(50), ForeignKey("metric_settings.metric_name"), nullable=False
    )
    value: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    calculated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    metric: Mapped["MetricSetting"] = relationship(back_populates="kpis")

    def __repr__(self) -> str:
        return f"Kpi({self.period!r}, {self.metric_name!r}, {self.value!r})"
