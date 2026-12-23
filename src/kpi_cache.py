"""Кэш KPI компании за месяц (таблица kpi).

Источник истины — sales. Кэш пересчитывается после каждой загрузки в той же
транзакции (вызывать recalculate_months до commit), поэтому расхождения с данными нет.
KPI с фильтром по менеджеру или отделу и произвольные периоды (квартал, год)
в кэш не попадают и считаются напрямую: queries.get_kpi_summary.
"""
from decimal import Decimal
from typing import Iterable

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from src.models import Kpi, MetricSetting
from src.queries import get_kpi_summary, month_range


def recalculate_month(session: Session, month: str) -> dict[str, Decimal]:
    """Пересчитывает активные метрики за месяц и заменяет строки кэша."""
    start, end = month_range(month)
    values = get_kpi_summary(session, start, end)
    active = set(session.scalars(
        select(MetricSetting.metric_name).where(MetricSetting.is_active.is_(True))))
    session.execute(delete(Kpi).where(Kpi.period == month))
    result = {}
    for name, value in values.items():
        if name in active:
            session.add(Kpi(period=month, metric_name=name, value=value))
            result[name] = value
    session.flush()
    return result


def recalculate_months(session: Session, months: Iterable[str]) -> None:
    """Вызывается после загрузки файла для всех месяцев, затронутых новыми строками."""
    for month in sorted(set(months)):
        recalculate_month(session, month)


def get_kpi_cached(session: Session, month: str) -> dict[str, Decimal]:
    """Читает KPI месяца из кэша; если строк нет (месяц ещё не считали), считает и сохраняет."""
    rows = session.execute(select(Kpi.metric_name, Kpi.value).where(Kpi.period == month)).all()
    if not rows:
        return recalculate_month(session, month)
    return {name: Decimal(value).quantize(Decimal("0.01")) for name, value in rows}
