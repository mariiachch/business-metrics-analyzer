from datetime import datetime
from typing import List, Optional

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base


class UploadLog(Base):
    """Журнал загрузок (US-08, ADR-005): кто, когда, какой файл, сколько строк."""

    __tablename__ = "upload_logs"
    __table_args__ = (
        CheckConstraint("status IN ('success','error')", name="status_valid"),
        CheckConstraint("rows_count >= 0", name="rows_nonneg"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    rows_count: Mapped[int] = mapped_column(nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False, index=True
    )

    user: Mapped["User"] = relationship(back_populates="uploads")
    sales: Mapped[List["Sale"]] = relationship(back_populates="upload")

    def __repr__(self) -> str:
        return f"UploadLog(id={self.id!r}, file={self.filename!r}, status={self.status!r})"
