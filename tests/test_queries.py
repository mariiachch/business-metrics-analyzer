from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from src.models import Sale, UploadLog
from src.queries import (get_kpi_summary, get_revenue_by_manager, get_revenue_by_month,
                         get_sales_by_month, get_sales_with_manager, get_total_revenue,
                         get_upload_log, month_range, quarter_range)
from tests.conftest import make_user

JAN = (date(2026, 1, 1), date(2026, 1, 31))


def test_month_and_quarter_range():
    assert month_range("2026-02") == (date(2026, 2, 1), date(2026, 2, 28))
    assert quarter_range(2026, 1) == (date(2026, 1, 1), date(2026, 3, 31))


def test_get_sales_by_month_filters_by_manager(session, data):
    sales = get_sales_by_month(session, "2026-01", manager_id=data["m1"].id)
    assert [s.revenue for s in sales] == [Decimal("1000.00"), Decimal("3000.00")]


def test_get_total_revenue(session, data):
    assert get_total_revenue(session, *JAN) == Decimal("15000.00")
    assert get_total_revenue(session, *JAN, department_id=data["d1"].id) == Decimal("6000.00")


def test_get_total_revenue_empty_period_is_zero(session, data):
    assert get_total_revenue(session, date(2025, 1, 1), date(2025, 1, 31)) == Decimal("0.00")


def test_kpi_summary_values_exact(session, data):
    kpi = get_kpi_summary(session, *JAN, department_id=data["d1"].id)
    assert kpi["revenue"] == Decimal("6000.00")
    assert kpi["avg_check"] == Decimal("300.00")
    assert kpi["conversion"] == Decimal("50.00")
    assert kpi["profitability"] == Decimal("46.67")


def test_kpi_summary_no_data_gives_zeros(session, data):
    """AC-02.2: нулевая выручка -> рентабельность 0%, остальное считается как обычно."""
    kpi = get_kpi_summary(session, date(2025, 5, 1), date(2025, 5, 31))
    assert set(kpi.values()) == {Decimal("0.00")}


def test_revenue_by_manager_sorted_desc_and_scoped(session, data):
    rows = get_revenue_by_manager(session, *JAN)
    assert [r[0] for r in rows] == ["Clara", "Anna", "Boris"]
    own = get_revenue_by_manager(session, *JAN, department_id=data["d1"].id)
    assert [r[0] for r in own] == ["Anna", "Boris"]          # AC-03.2


def test_revenue_by_month(session, data):
    rows = get_revenue_by_month(session, date(2026, 1, 1), date(2026, 3, 31))
    assert rows == [("2026-01", Decimal("15000.00")), ("2026-02", Decimal("500.00"))]


def test_sales_with_manager_join(session, data):
    rows = get_sales_with_manager(session, *JAN)
    assert len(rows) == 4 and rows[0].full_name == "Anna"


def test_upload_log_success_and_error(session, data):
    ok = UploadLog(user_id=data["m1"].id, filename="jan.xlsx", rows_count=2, status="success")
    bad = UploadLog(user_id=data["m2"].id, filename="bad.csv", rows_count=0, status="error",
                    error_message="Нет колонки «Выручка»")
    session.add_all([ok, bad])
    session.commit()
    log = get_upload_log(session)
    assert {r.status for r in log} == {"success", "error"}
    assert any(r.error_message == "Нет колонки «Выручка»" for r in log)


# --- ограничения целостности схемы ---
def test_negative_revenue_rejected(session, data):
    session.add(Sale(sale_date=date(2026, 1, 1), revenue=Decimal("-1"), cost=Decimal("0"),
                     orders_count=1, leads_count=1, manager_id=data["m1"].id))
    with pytest.raises(IntegrityError):
        session.commit()


def test_invalid_role_rejected(session):
    session.add(make_user("hacker", "superuser"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_sale_requires_existing_manager(session):
    session.add(Sale(sale_date=date(2026, 1, 1), revenue=Decimal("1"), cost=Decimal("0"),
                     orders_count=1, leads_count=1, manager_id=999))
    with pytest.raises(IntegrityError):
        session.commit()
