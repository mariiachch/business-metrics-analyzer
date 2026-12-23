"""Наполнение БД тестовыми данными (воспроизводимо: seed = 42).

Состав соответствует интервью: 15 пользователей — директор, 3 руководителя отделов,
8 менеджеров, 2 аналитика, администратор. Пароль всех тестовых учёток — "demo123"
(хранится только sha256-хэш; в приложении будет использоваться bcrypt).
Запуск из корня проекта:  python -m scripts.seed_data
"""
import hashlib
import random
from datetime import date, timedelta
from decimal import Decimal

from faker import Faker
from sqlalchemy.orm import Session

from src.database import SessionLocal
from src.kpi_cache import recalculate_months
from src.models import Department, MetricSetting, Sale, UploadLog, User

SEED = 42
fake = Faker("ru_RU")
Faker.seed(SEED)               # воспроизводимость Faker
rng = random.Random(SEED)      # воспроизводимость остальных случайных значений

DEPARTMENTS = ["Розничные продажи", "Корпоративные продажи", "Дистрибуция"]
START, DAYS = date(2026, 1, 1), 273            # 1 января – 30 сентября 2026


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _user(username: str, role: str, dept: Department | None) -> User:
    return User(username=username, email=f"{username}@bma.example", full_name=fake.name(),
                password_hash=_hash("demo123"), role=role,
                department_id=dept.id if dept else None)


def seed_departments(session: Session) -> list[Department]:
    items = [Department(name=n) for n in DEPARTMENTS]
    session.add_all(items)
    session.commit()
    return items


def seed_users(session: Session, depts: list[Department]) -> list[User]:
    users = [_user("director", "director", None), _user("admin", "admin", None),
             _user("analyst1", "analyst", None), _user("analyst2", "analyst", None)]
    for i, dept in enumerate(depts, start=1):
        users.append(_user(f"head{i}", "dept_head", dept))
    per_dept = [3, 3, 2]                       # всего 8 менеджеров
    n = 1
    for dept, cnt in zip(depts, per_dept):
        for _ in range(cnt):
            users.append(_user(f"manager{n}", "manager", dept))
            n += 1
    session.add_all(users)
    session.commit()
    return users


def seed_metric_settings(session: Session) -> None:
    session.add_all([
        MetricSetting(metric_name="revenue", formula="SUM(revenue)", is_active=True,
                      description="Выручка за период"),
        MetricSetting(metric_name="avg_check", formula="SUM(revenue) / SUM(orders_count)",
                      is_active=True, description="Средний чек"),
        MetricSetting(metric_name="conversion", formula="SUM(orders_count) / SUM(leads_count) * 100",
                      is_active=True, description="Конверсия из заявки в продажу, %"),
        MetricSetting(metric_name="profitability",
                      formula="(SUM(revenue) - SUM(cost)) / SUM(revenue) * 100",
                      is_active=True, description="Рентабельность, %; 0 при нулевой выручке"),
    ])
    session.commit()


def seed_sales(session: Session, users: list[User], per_manager: int = 120) -> int:
    """По одной загрузке на менеджера: журнал + строки продаж (как в ADR-005)."""
    total = 0
    for manager in [u for u in users if u.role == "manager"]:
        log = UploadLog(user_id=manager.id, filename=f"{manager.username}_sales.xlsx",
                        rows_count=per_manager, status="success")
        session.add(log)
        session.flush()                        # получаем log.id
        for _ in range(per_manager):
            revenue = Decimal(str(round(rng.uniform(1000, 100000), 2)))
            cost = (revenue * Decimal(str(round(rng.uniform(0.4, 0.9), 2)))).quantize(Decimal("0.01"))
            orders = rng.randint(1, 20)
            session.add(Sale(
                sale_date=START + timedelta(days=rng.randint(0, DAYS - 1)),
                revenue=revenue, cost=cost, orders_count=orders,
                leads_count=orders + rng.randint(0, 15),   # заявок не меньше заказов
                manager_id=manager.id, upload_id=log.id))
            total += 1
    # одна неудачная загрузка для демонстрации журнала (AC-08.2)
    first = next(u for u in users if u.role == "manager")
    session.add(UploadLog(user_id=first.id, filename="broken.csv", rows_count=0,
                          status="error", error_message="Нет колонки «Выручка»"))
    session.commit()
    recalculate_months(session, {(START + timedelta(days=d)).strftime("%Y-%m") for d in range(DAYS)})
    session.commit()
    return total


def main() -> None:
    session = SessionLocal()
    try:
        depts = seed_departments(session)
        users = seed_users(session, depts)
        seed_metric_settings(session)
        sales = seed_sales(session, users)
        print(f"Создано: отделов – {len(depts)}, пользователей – {len(users)}, продаж – {sales}")
    finally:
        session.close()


if __name__ == "__main__":
    main()
