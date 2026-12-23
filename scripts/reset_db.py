"""Очистка данных (схема остаётся). Запуск:  python -m scripts.reset_db --yes"""
import sys

from sqlalchemy import text

from src.database import IS_SQLITE, engine
from src.models import Department, Kpi, MetricSetting, Sale, UploadLog, User

# порядок: сначала дочерние таблицы, затем родительские (целостность FK)
TABLES = [Kpi, Sale, UploadLog, MetricSetting, User, Department]


def main() -> None:
    if "--yes" not in sys.argv:
        sys.exit("Скрипт удалит все данные. Повторите с флагом --yes")
    with engine.begin() as conn:
        if IS_SQLITE:
            for model in TABLES:
                conn.execute(model.__table__.delete())
            has_seq = conn.execute(
                text("SELECT 1 FROM sqlite_master WHERE name='sqlite_sequence'")).first()
            if has_seq:
                conn.execute(text("DELETE FROM sqlite_sequence"))
        else:
            names = ", ".join(m.__tablename__ for m in TABLES)
            conn.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
    print("Таблицы очищены")


if __name__ == "__main__":
    main()
