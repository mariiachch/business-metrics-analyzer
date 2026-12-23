from typing import List

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base


class Department(Base):
    """Отдел продаж. Руководитель отдела видит только свой отдел (US-03)."""

    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)

    users: Mapped[List["User"]] = relationship(back_populates="department")

    def __repr__(self) -> str:
        return f"Department(id={self.id!r}, name={self.name!r})"
