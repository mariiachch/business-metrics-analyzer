"""Запросы к БД через select() и Session.execute() (SQLAlchemy 2.0).

Формулы KPI едины для всех (таблица metric_settings):
  выручка      = SUM(revenue)
  средний чек  = SUM(revenue) / SUM(orders_count)
  конверсия    = SUM(orders_count) / SUM(leads_count) * 100
  рентабельность = (SUM(revenue) - SUM(cost)) / SUM(revenue) * 100
Агрегаты считает СУБД; месячные KPI компании кэшируются в таблице kpi (src/kpi_cache.py).
Ограничение по роли передаётся параметрами manager_id / department_id
(их выставляет AccessPolicy в сервисах, ADR-003).
"""
import calendar
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import Select, extract, func, select
from sqlalchemy.orm import Session

from src.models import Sale, UploadLog, User

ZERO = Decimal("0.00")
CENT = Decimal("0.01")


def month_range(month: str) -> tuple[date, date]:
    """'2026-01' -> (2026-01-01, 2026-01-31)."""
    year, mon = (int(x) for x in month.split("-"))
    return date(year, mon, 1), date(year, mon, calendar.monthrange(year, mon)[1])


def quarter_range(year: int, quarter: int) -> tuple[date, date]:
    first_month = 3 * (quarter - 1) + 1
    return date(year, first_month, 1), month_range(f"{year}-{first_month + 2:02d}")[1]


def _scope(stmt: Select, start: date, end: date,
           manager_id: int | None, department_id: int | None) -> Select:
    """Период (обе границы включительно) и ограничение видимости по роли."""
    stmt = stmt.where(Sale.sale_date >= start, Sale.sale_date <= end)
    if manager_id is not None:
        stmt = stmt.where(Sale.manager_id == manager_id)
    if department_id is not None:
        stmt = stmt.join(User, Sale.manager_id == User.id).where(
            User.department_id == department_id
        )
    return stmt


def _money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def get_sales_by_month(session: Session, month: str, manager_id: int | None = None,
                       department_id: int | None = None) -> list[Sale]:
    """1. Все продажи за месяц (для «Мои продажи», US-07)."""
    start, end = month_range(month)
    stmt = _scope(select(Sale), start, end, manager_id, department_id)
    return list(session.scalars(stmt.order_by(Sale.sale_date, Sale.id)).all())


def get_total_revenue(session: Session, start: date, end: date,
                      manager_id: int | None = None,
                      department_id: int | None = None) -> Decimal:
    """2. Суммарная выручка за период."""
    stmt = _scope(select(func.sum(Sale.revenue)), start, end, manager_id, department_id)
    return _money(session.execute(stmt).scalar() or ZERO)


def get_kpi_summary(session: Session, start: date, end: date,
                    manager_id: int | None = None,
                    department_id: int | None = None) -> dict:
    """3. Сводка четырёх KPI за период (US-02). Деление на ноль даёт 0 (AC-02.2)."""
    stmt = _scope(
        select(
            func.coalesce(func.sum(Sale.revenue), 0).label("revenue"),
            func.coalesce(func.sum(Sale.cost), 0).label("cost"),
            func.coalesce(func.sum(Sale.orders_count), 0).label("orders"),
            func.coalesce(func.sum(Sale.leads_count), 0).label("leads"),
        ),
        start, end, manager_id, department_id,
    )
    row = session.execute(stmt).one()
    revenue, cost = Decimal(str(row.revenue)), Decimal(str(row.cost))
    orders, leads = int(row.orders), int(row.leads)
    return {
        "revenue": _money(revenue),
        "avg_check": _money(revenue / orders) if orders else ZERO,
        "conversion": _money(Decimal(orders) / leads * 100) if leads else ZERO,
        "profitability": _money((revenue - cost) / revenue * 100) if revenue > 0 else ZERO,
    }


def get_revenue_by_manager(session: Session, start: date, end: date,
                           department_id: int | None = None) -> list[tuple[str, Decimal]]:
    """4. Выручка по менеджерам, от большей к меньшей (US-03)."""
    stmt = (
        select(User.full_name, func.sum(Sale.revenue).label("revenue"))
        .join(User, Sale.manager_id == User.id)
        .where(Sale.sale_date >= start, Sale.sale_date <= end)
        .group_by(User.id, User.full_name)
        .order_by(func.sum(Sale.revenue).desc())
    )
    if department_id is not None:
        stmt = stmt.where(User.department_id == department_id)
    return [(name, _money(rev)) for name, rev in session.execute(stmt).all()]


def get_revenue_by_month(session: Session, start: date, end: date,
                         manager_id: int | None = None,
                         department_id: int | None = None) -> list[tuple[str, Decimal]]:
    """5. Отчёт «выручка по месяцам» (US-04); итог считает слой Application."""
    year = extract("year", Sale.sale_date)
    mon = extract("month", Sale.sale_date)
    stmt = _scope(
        select(year.label("y"), mon.label("m"), func.sum(Sale.revenue).label("revenue")),
        start, end, manager_id, department_id,
    ).group_by(year, mon).order_by(year, mon)
    return [(f"{int(y)}-{int(m):02d}", _money(rev)) for y, m, rev in session.execute(stmt).all()]


def get_sales_with_manager(session: Session, start: date, end: date):
    """6. Продажи с именем менеджера и отдела (JOIN)."""
    stmt = (
        select(Sale.sale_date, User.full_name, Sale.revenue, Sale.cost)
        .join(User, Sale.manager_id == User.id)
        .where(Sale.sale_date >= start, Sale.sale_date <= end)
        .order_by(Sale.sale_date, Sale.id)
    )
    return session.execute(stmt).all()


def get_upload_log(session: Session, limit: int = 50) -> list[tuple]:
    """7. Журнал загрузок (US-08): дата, сотрудник, файл, строки, статус, причина."""
    stmt = (
        select(UploadLog.uploaded_at, User.full_name, UploadLog.filename,
               UploadLog.rows_count, UploadLog.status, UploadLog.error_message)
        .join(User, UploadLog.user_id == User.id)
        .order_by(UploadLog.uploaded_at.desc(), UploadLog.id.desc())
        .limit(limit)
    )
    return list(session.execute(stmt).all())
