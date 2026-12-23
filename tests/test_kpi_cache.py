from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from src.kpi_cache import get_kpi_cached, recalculate_month, recalculate_months
from src.models import Kpi, MetricSetting, Sale
from src.queries import get_kpi_summary, month_range


@pytest.fixture
def metrics(session, data):
    session.add_all([
        MetricSetting(metric_name=n, formula="-", is_active=True)
        for n in ("revenue", "avg_check", "conversion", "profitability")
    ])
    session.commit()


def test_recalculate_month_matches_live_calculation(session, data, metrics):
    cached = recalculate_month(session, "2026-01")
    session.commit()
    assert cached == get_kpi_summary(session, *month_range("2026-01"))
    assert session.query(Kpi).filter_by(period="2026-01").count() == 4


def test_cache_is_refreshed_after_new_upload(session, data, metrics):
    before = get_kpi_cached(session, "2026-01")["revenue"]
    session.add(Sale(sale_date=date(2026, 1, 30), revenue=Decimal("1000"), cost=Decimal("0"),
                     orders_count=1, leads_count=1, manager_id=data["m1"].id))
    recalculate_months(session, {"2026-01"})      # как после загрузки файла
    session.commit()
    assert get_kpi_cached(session, "2026-01")["revenue"] == before + Decimal("1000.00")


def test_cached_read_does_not_duplicate_rows(session, data, metrics):
    get_kpi_cached(session, "2026-01")
    get_kpi_cached(session, "2026-01")
    session.commit()
    assert session.query(Kpi).filter_by(period="2026-01").count() == 4


def test_inactive_metric_is_not_cached(session, data, metrics):
    session.execute(select(MetricSetting).where(MetricSetting.metric_name == "conversion")
                    ).scalar_one().is_active = False
    session.commit()
    assert "conversion" not in recalculate_month(session, "2026-01")


def test_kpi_unique_per_period_and_metric(session, data, metrics):
    session.add_all([Kpi(period="2026-01", metric_name="revenue", value=1),
                     Kpi(period="2026-01", metric_name="revenue", value=2)])
    with pytest.raises(IntegrityError):
        session.commit()


def test_kpi_requires_existing_metric(session, data):
    session.add(Kpi(period="2026-01", metric_name="unknown", value=1))
    with pytest.raises(IntegrityError):
        session.commit()
