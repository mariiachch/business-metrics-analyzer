# Схема базы данных Business Metrics Analyzer

СУБД: PostgreSQL 16 (ADR-002); для разработки и автотестов допускается SQLite. Схема создаётся только миграциями Alembic.

## 1. ER-диаграмма

![ER-диаграмма](./er_diagram.png)

Исходник: [er_diagram.puml](./er_diagram.puml).

## 2. Таблицы

### departments
| Колонка | Тип | Ограничения | Описание |
|---|---|---|---|
| id | INTEGER | PK, autoincrement | Идентификатор |
| name | VARCHAR(100) | UNIQUE, NOT NULL | Название отдела |

### users
| Колонка | Тип | Ограничения | Описание |
|---|---|---|---|
| id | INTEGER | PK, autoincrement | Идентификатор |
| username | VARCHAR(50) | UNIQUE, NOT NULL | Логин |
| email | VARCHAR(100) | UNIQUE, NOT NULL | Электронная почта |
| full_name | VARCHAR(100) | NOT NULL | ФИО (в отчётах по менеджерам) |
| password_hash | VARCHAR(255) | NOT NULL | Хэш пароля |
| role | VARCHAR(20) | NOT NULL, CHECK IN (director, dept_head, manager, analyst, admin) | Роль |
| department_id | INTEGER | FK → departments.id, NULL | Отдел (у директора, аналитика и администратора пусто) |
| created_at | TIMESTAMP | NOT NULL, default now | Дата создания |

### upload_logs
| Колонка | Тип | Ограничения | Описание |
|---|---|---|---|
| id | INTEGER | PK | Идентификатор загрузки |
| user_id | INTEGER | FK → users.id, NOT NULL | Кто загрузил |
| filename | VARCHAR(255) | NOT NULL | Имя файла (сам файл не хранится, ADR-005) |
| rows_count | INTEGER | NOT NULL, ≥ 0 | Число загруженных строк |
| status | VARCHAR(10) | NOT NULL, CHECK IN (success, error) | Результат |
| error_message | TEXT | NULL | Причина ошибки (для status = error) |
| uploaded_at | TIMESTAMP | NOT NULL, default now | Когда загружено |

### sales
| Колонка | Тип | Ограничения | Описание |
|---|---|---|---|
| id | INTEGER | PK | Идентификатор строки продаж |
| sale_date | DATE | NOT NULL | Колонка файла «Дата» |
| revenue | NUMERIC(12,2) | NOT NULL, ≥ 0 | «Выручка» |
| cost | NUMERIC(12,2) | NOT NULL, ≥ 0 | «Затраты» |
| orders_count | INTEGER | NOT NULL, ≥ 0 | «Заказы» (проданные сделки) |
| leads_count | INTEGER | NOT NULL, ≥ orders_count | «Заявки» (для конверсии) |
| manager_id | INTEGER | FK → users.id, NOT NULL | Менеджер |
| upload_id | INTEGER | FK → upload_logs.id, NULL | Из какой загрузки строка (поиск источника ошибки, US-08) |

### kpi
| Колонка | Тип | Ограничения | Описание |
|---|---|---|---|
| id | INTEGER | PK | Идентификатор |
| period | VARCHAR(7) | NOT NULL | Месяц в формате `YYYY-MM` |
| metric_name | VARCHAR(50) | FK → metric_settings.metric_name, NOT NULL | Показатель |
| value | NUMERIC(12,4) | NOT NULL | Значение за месяц по всей компании |
| calculated_at | TIMESTAMP | NOT NULL, default now | Когда пересчитано |

UNIQUE (period, metric_name): один показатель за месяц хранится один раз.

### metric_settings
| Колонка | Тип | Ограничения | Описание |
|---|---|---|---|
| id | INTEGER | PK | Идентификатор |
| metric_name | VARCHAR(50) | UNIQUE, NOT NULL | Код показателя |
| formula | TEXT | NOT NULL | Единая формула расчёта |
| is_active | BOOLEAN | NOT NULL | Используется ли показатель |
| description | VARCHAR(255) | NULL | Описание (добавлено миграцией 0002) |

## 3. Связи

| Родительская таблица | Дочерняя таблица | Тип | Ключ |
|---|---|---|---|
| departments | users | 1:N | users.department_id → departments.id |
| users | sales | 1:N | sales.manager_id → users.id |
| users | upload_logs | 1:N | upload_logs.user_id → users.id |
| upload_logs | sales | 1:N | sales.upload_id → upload_logs.id |
| metric_settings | kpi | 1:N | kpi.metric_name → metric_settings.metric_name |

## 4. Индексы

| Таблица | Индекс | Назначение |
|---|---|---|
| sales | idx_sales_date_manager (sale_date, manager_id) | Агрегаты KPI за период и по менеджеру (требование: год ≤ 5 с) |
| sales | ix_sales_upload_id | Строки конкретной загрузки |
| users | ix_users_department_id | Выборка менеджеров отдела (US-03) |
| kpi | idx_kpi_period | Чтение кэша KPI за месяц |
| upload_logs | ix_upload_logs_uploaded_at, ix_upload_logs_user_id | Просмотр журнала (US-08) |

## 5. Миграции

| Ревизия | Описание | Дата |
|---|---|---|
| 0001 | Создание начальных таблиц | 2026-12-20 |
| 0002 | Добавление metric_settings.description | 2026-12-20 |
| 0003 | Таблица kpi (кэш KPI по месяцам) | 2026-12-20 |

## 6. Отличия от шаблона задания и обоснование

| Шаблон | Решение | Почему |
|---|---|---|
| Таблица Report с file_path | **Не создаётся** | ADR-005 и US-05: файлы не хранятся, Excel строится из данных на экране. Если понадобится история отчётов, таблица добавляется миграцией |
| Таблица Product, `sales.product_id` | **Не создаётся** | В выгрузке (колонки «Дата», «Менеджер», «Выручка», «Затраты», «Заказы», «Заявки») товара нет, ни одно требование или история его не используют |
| `sales.month` | **Удалено** | Производно от `sale_date`: транзитивная зависимость, нарушение 3НФ. Месяц получается через `EXTRACT`, фильтрация идёт по диапазону дат с индексом |
| — | Добавлена `departments` и `users.department_id` | Руководитель видит свой отдел (US-03, US-06, ADR-003); отдел вынесен в справочник, чтобы не дублировать название (3НФ) |
| — | Добавлена `upload_logs` | US-08, AC-08.1, AC-08.2, ADR-005 |
| — | Добавлено `sales.leads_count` | Конверсия = заказы / заявки (колонка «Заявки» из ADR-005) |
| — | Добавлено `users.full_name` | Отчёт по менеджерам показывает людей, а не логины |

## 7. Кэш KPI

Таблица `kpi` хранит четыре показателя компании за календарный месяц. Источник истины — `sales`:

- после каждой загрузки (в той же транзакции, что и запись строк и журнала) вызывается `recalculate_months()` для затронутых месяцев, поэтому кэш не расходится с данными (`src/kpi_cache.py`);
- `get_kpi_cached()` читает месяц из кэша, а если строк нет — считает и сохраняет;
- пересчитываются только активные метрики (`metric_settings.is_active`);
- в кэш не попадают KPI с фильтром по менеджеру или отделу и периоды длиннее месяца (квартал, год): средний чек и конверсия — отношения, их нельзя получить сложением месячных значений. Такие запросы считаются напрямую из `sales` по индексу `idx_sales_date_manager`.

## 8. Проверка на 3НФ

- **1НФ:** все атрибуты атомарны, у каждой таблицы есть первичный ключ.
- **2НФ:** все первичные ключи простые (один столбец), частичных зависимостей быть не может.
- **3НФ:** неключевые атрибуты зависят только от ключа. Название отдела вынесено в `departments`; месяц не хранится, а вычисляется из даты; имя менеджера хранится только в `users`.

## 9. Правила целостности и безопасности

- Выручка, затраты и количества неотрицательны; заявок не меньше заказов (CHECK).
- Роль ограничена списком из пяти значений (CHECK).
- Загрузка либо сохраняет все строки вместе с записью журнала `success`, либо откатывается; запись `error` пишется отдельной транзакцией (ADR-005).
- Одно значение показателя за месяц (UNIQUE), показатель должен быть в справочнике `metric_settings` (FK).
- Видимость данных по ролям обеспечивает слой приложения (AccessPolicy, ADR-003): запросы в `src/queries.py` принимают `manager_id` / `department_id`.
- Хранится только хэш пароля.

## 10. Формулы KPI

| Показатель | Формула | Деление на ноль |
|---|---|---|
| Выручка | SUM(revenue) | – |
| Средний чек | SUM(revenue) / SUM(orders_count) | 0 |
| Конверсия, % | SUM(orders_count) / SUM(leads_count) × 100 | 0 |
| Рентабельность, % | (SUM(revenue) − SUM(cost)) / SUM(revenue) × 100 | 0 при нулевой выручке (AC-02.2) |

Средний чек считается как отношение сумм, а не как среднее отношений по строкам: иначе строки с разным числом заказов вносят искажённый вклад.
