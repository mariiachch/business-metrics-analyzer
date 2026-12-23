from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.database import Base
from src.models import Department, Sale, UploadLog, User


@pytest.fixture
def session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _fk(dbapi_connection, _):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    yield db
    db.close()
    Base.metadata.drop_all(engine)


def make_user(username, role, dept=None):
    return User(username=username, email=f"{username}@example.com",
                full_name=username.title(), password_hash="x", role=role,
                department_id=dept.id if dept else None)


@pytest.fixture
def data(session):
    """Два отдела, два менеджера в первом, один во втором; продажи в январе и феврале."""
    d1, d2 = Department(name="Отдел 1"), Department(name="Отдел 2")
    session.add_all([d1, d2])
    session.commit()
    m1, m2, m3 = (make_user("anna", "manager", d1), make_user("boris", "manager", d1),
                  make_user("clara", "manager", d2))
    session.add_all([m1, m2, m3])
    session.commit()

    def sale(day, rev, cost, orders, leads, mgr):
        return Sale(sale_date=day, revenue=Decimal(rev), cost=Decimal(cost),
                    orders_count=orders, leads_count=leads, manager_id=mgr.id)

    session.add_all([
        sale(date(2026, 1, 10), "1000.00", "700.00", 5, 10, m1),
        sale(date(2026, 1, 20), "3000.00", "1500.00", 5, 10, m1),
        sale(date(2026, 1, 25), "2000.00", "1000.00", 10, 20, m2),
        sale(date(2026, 2, 5), "500.00", "400.00", 1, 2, m1),
        sale(date(2026, 1, 15), "9000.00", "6000.00", 3, 3, m3),
    ])
    session.commit()
    return {"d1": d1, "d2": d2, "m1": m1, "m2": m2, "m3": m3}
