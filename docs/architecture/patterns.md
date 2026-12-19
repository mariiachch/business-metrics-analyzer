# Паттерны проектирования

Документ описывает паттерны, выбранные для приложения «Business Metrics Analyzer» (слоистый монолит, см. [ADR-001](adr/ADR-001.md)). Общая картина архитектуры – в [README.md](README.md).

## 1. Выбор паттернов

| Паттерн | Где применяется | Обоснование | Альтернативы |
|---|---|---|---|
| Repository | Данные о продажах, пользователях и журнале загрузок | Изолирует бизнес-логику от SQLAlchemy, упрощает тестирование | Прямые запросы к ORM из сервисов |
| Unit of Work | Импорт данных вместе с записью в журнал | Атомарность: при ошибке в файле данные не сохраняются (AC-01.2) | Ручное управление транзакциями |
| Service Layer | Загрузка данных, расчёт KPI, отчёты, права доступа | Инкапсулирует сценарии, контроллеры остаются тонкими | Логика в контроллерах |
| Strategy | Формулы выручки, среднего чека, конверсии и рентабельности | Единые формулы у всех (US-02), новый показатель без изменения сервиса | Жёстко заданные формулы |
| Factory | Отчёт по месяцам и сводка по менеджерам (US-04) | Новый тип отчёта добавляется без изменения ReportService | Цепочка условных операторов |
| DTO | Передача данных через API | Чёткий контракт, модели ORM не выходят наружу | Прямая отдача ORM-моделей |
| Adapter | Запись в Excel (ExcelReportGenerator), JWT (JwtProvider) | Изоляция openpyxl и библиотеки токенов; чтение Excel/CSV выполняет сервис импорта средствами pandas | Прямые вызовы библиотек в сервисах |

## 2. Паттерны по функциональным областям

| Область | Паттерны |
|---|---|
| Вход, учётные записи и роли (US-06) | Service Layer (AuthService, UserService), Repository, Adapter (JwtProvider), DTO |
| Загрузка и проверка выгрузок (US-01) | Service Layer (SalesImportService), Unit of Work, Repository |
| Расчёт KPI (US-02) | Strategy, Service Layer (KpiService) |
| Результаты отдела и «Мои продажи» (US-03, US-07) | Service Layer, DTO, AccessPolicy |
| Отчёты и экспорт в Excel (US-04, US-05) | Factory, Adapter (ExcelReportGenerator), Service Layer |
| Журнал загрузок (US-08) | Repository (журнал входит в UnitOfWork), Service Layer (запись делает SalesImportService); успех фиксируется вместе с данными, ошибка отдельной транзакцией. Чтение журнала – запрос REST API без бизнес-логики |

## 3. Фрагменты кода

### 3.1 Repository + Unit of Work

```python
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import func


# Domain
@dataclass
class Sale:
    day: date
    manager_id: int
    revenue: Decimal
    cost: Decimal
    orders: int
    leads: int
    id: int | None = None


@dataclass
class UploadRecord:
    id: int
    status: str = "processing"
    rows: int = 0


class ISaleRepository(ABC):
    @abstractmethod
    def add_many(self, sales: list[Sale]) -> None: ...

    @abstractmethod
    def get_by_period(self, start: date, end: date,
                      manager_ids: list[int] | None = None) -> list[Sale]: ...

    @abstractmethod
    def get_totals(self, start: date, end: date,
                   manager_ids: list[int] | None = None) -> dict[str, float]: ...


class IUploadLogRepository(ABC):
    @abstractmethod
    def mark_success(self, upload_id: int, rows: int) -> None: ...


# Application
class IUnitOfWork(ABC):
    sales: ISaleRepository
    uploads: IUploadLogRepository

    @abstractmethod
    def __enter__(self) -> "IUnitOfWork": ...

    @abstractmethod
    def __exit__(self, exc_type, exc_val, exc_tb) -> None: ...


def save_import(uow: IUnitOfWork, upload_id: int, sales: list[Sale]) -> int:
    with uow:
        uow.sales.add_many(sales)
        uow.uploads.mark_success(upload_id, len(sales))
    return len(sales)


# Infrastructure (таблицы связываются с классами через registry.map_imperatively)
class SqlSaleRepository(ISaleRepository):
    def __init__(self, session):
        self.session = session

    def add_many(self, sales):
        self.session.add_all(sales)
        self.session.flush()

    def get_by_period(self, start, end, manager_ids=None):
        query = self.session.query(Sale).filter(Sale.day.between(start, end))
        if manager_ids is not None:
            query = query.filter(Sale.manager_id.in_(manager_ids))
        return query.all()

    def get_totals(self, start, end, manager_ids=None):
        query = self.session.query(
            func.coalesce(func.sum(Sale.revenue), 0),
            func.coalesce(func.sum(Sale.cost), 0),
            func.coalesce(func.sum(Sale.orders), 0),
            func.coalesce(func.sum(Sale.leads), 0),
        ).filter(Sale.day.between(start, end))
        if manager_ids is not None:
            query = query.filter(Sale.manager_id.in_(manager_ids))
        revenue, cost, orders, leads = query.one()
        return {"revenue": float(revenue), "cost": float(cost),
                "orders": float(orders), "leads": float(leads)}


class SqlUploadLogRepository(IUploadLogRepository):
    def __init__(self, session):
        self.session = session

    def mark_success(self, upload_id, rows):
        record = self.session.get(UploadRecord, upload_id)
        record.status, record.rows = "success", rows


class UnitOfWork(IUnitOfWork):
    def __init__(self, session_factory):
        self.session_factory = session_factory

    def __enter__(self):
        self.session = self.session_factory()
        self.sales = SqlSaleRepository(self.session)
        self.uploads = SqlUploadLogRepository(self.session)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            if exc_type is None:
                self.session.commit()
            else:
                self.session.rollback()
        finally:
            self.session.close()
```

На диаграмме компонентов показан реализующий блок `UnitOfWork` (со связью с `SqlSaleRepository`); репозиторий журнала `SqlUploadLogRepository` входит в него и отдельно не выведен. В коде сервис зависит от абстракции `IUnitOfWork` и интерфейсов репозиториев, а не от реализаций: абстракция нужна для подмены в тестах, на диаграмме эта зависимость показана на реализацию.

Метод `get_totals` считает суммы SQL-запросом в БД, а не в Python: так выполняется требование AD-01 (расчёт за год не дольше 5 секунд). `KpiService` передаёт полученные суммы в `KpiCalculator`. Строки продаж и статус «успешно» фиксируются одной транзакцией. Если возникает ошибка, всё откатывается, а статус «ошибка» с причиной записывается отдельной транзакцией (AC-08.2).

### 3.2 Strategy для расчёта KPI

```python
from abc import ABC, abstractmethod


class KpiStrategy(ABC):
    @abstractmethod
    def calculate(self, totals: dict[str, float]) -> float: ...


class RevenueStrategy(KpiStrategy):
    def calculate(self, totals):
        return totals["revenue"]


class ProfitabilityStrategy(KpiStrategy):
    def calculate(self, totals):
        revenue = totals["revenue"]
        return 0.0 if revenue == 0 else (revenue - totals["cost"]) / revenue * 100


class AverageCheckStrategy(KpiStrategy):
    def calculate(self, totals):
        orders = totals["orders"]
        return 0.0 if orders == 0 else totals["revenue"] / orders


class ConversionStrategy(KpiStrategy):
    def calculate(self, totals):
        leads = totals["leads"]
        return 0.0 if leads == 0 else totals["orders"] / leads * 100


class KpiCalculator:
    def __init__(self, strategies: dict[str, KpiStrategy]):
        self.strategies = strategies

    def calculate_all(self, totals: dict[str, float]) -> dict[str, float]:
        return {name: s.calculate(totals) for name, s in self.strategies.items()}
```

`KpiService` получает суммы за период и передаёт их в `KpiCalculator`. Суммы берутся из колонок файла «Выручка», «Затраты», «Заказы» и «Заявки» (AC-01.1). Средний чек = выручка / заказы, конверсия = заказы / заявки × 100 %, рентабельность = (выручка – затраты) / выручка × 100 %. При нулевой выручке рентабельность равна 0 % (AC-02.2).

### 3.3 Factory для отчётов

```python
from abc import ABC, abstractmethod


class Report(ABC):
    @abstractmethod
    def build(self, period: str) -> dict: ...


class MonthlyRevenueReport(Report):
    def build(self, period: str) -> dict:
        return {"type": "monthly_revenue", "period": period}


class ManagerSummaryReport(Report):
    def build(self, period: str) -> dict:
        return {"type": "manager_summary", "period": period}


class ReportFactory:
    _registry = {"monthly": MonthlyRevenueReport, "managers": ManagerSummaryReport}

    @classmethod
    def create(cls, report_type: str) -> Report:
        try:
            return cls._registry[report_type]()
        except KeyError:
            raise ValueError(f"Неизвестный тип отчёта: {report_type}")
```

Новый тип отчёта добавляется классом и записью в реестр, `ReportService` при этом не меняется.
