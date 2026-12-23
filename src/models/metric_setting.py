from typing import List, Optional

from sqlalchemy import Boolean, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base


class MetricSetting(Base):
    """Справочник показателей и их формул; на него ссылается кэш kpi."""

    __tablename__ = "metric_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    metric_name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    formula: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    description: Mapped[Optional[str]] = mapped_column(String(255))

    kpis: Mapped[List["Kpi"]] = relationship(back_populates="metric")

    def __repr__(self) -> str:
        return f"MetricSetting({self.metric_name!r}, active={self.is_active!r})"
