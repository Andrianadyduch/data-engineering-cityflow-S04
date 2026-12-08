Репозиторій для виконання лабораторних робіт з дисципліни методи та технології інженерії даних
## Середовище
Python 3.9.6

Student ID:S04
Проєкт містить первинне профілювання даних CITYFLOW про клієнтів, заклади, товари та замовлення.

Використано 4 файли:
- `customers.csv`
- `merchants.csv`
- `products.csv`
- `orders.csv`

Raw-дані розміщені в `data/raw/` та не змінюються під час аналізу.

## Структура проєкту
data/
  raw/
  sample/
notebooks/
  01_source_profiling.ipynb
docs/
  data_dictionary.md
  data_quality_findings.md
  architecture_v0.png
notebooks/
  01_source_profiling.ipynb
src/
tests/
README.md
reguiremrnts.txt


## Архітектура
`docs/architecture_v0.png`

## Висновки
1. У даних виявлено повні дублікати записів.
2. У `customers.csv` є 5 пропущених номерів телефону та неузгоджене значення міста.
3. У `orders.csv` виявлено проблемні дати, підозріле значення валюти.
4. У `products.csv` виявлено відсутнє посилання на заклад, неузгоджену категорію та нульову ціну.
5. Виявлені проблеми задокументовано без зміни raw-даних.

## Обмеження
Не всі бізнес-правила відомі, тому непідтверджені правила позначаються як припущення, а підозрілі значення не виправляються автоматично.
---

## Лабораторна робота №2. Завантаження даних у PostgreSQL

**Student ID:** S04

### Мета
Реалізувати відтворюване завантаження даних CITYFLOW із CSV-файлів у PostgreSQL із перевіркою якості, аудитом записів і підтримкою транзакцій.

### Джерела даних
У лабораторній роботі використовуються п'ять CSV-файлів:
- `customers.csv`
- `merchants.csv`
- `products.csv`
- `orders.csv`
- `order_items.csv`

Оригінальні CSV-файли зберігаються в `data/raw/` і не змінюються під час обробки. Raw-дані та дампи бази даних не додаються до Git.

### Структура бази даних
База даних PostgreSQL `cityflow_s04` містить три схеми:
- `stg` — початкові записи CSV у форматі JSONB разом із метаданими завантаження;
- `core` — перевірені структуровані дані;
- `audit` — історія запусків і результати перевірки кожного запису.

ER-діаграма: `docs/lab02/er_diagram.md`.

### Відповідність джерел і таблиць

| CSV-файл | Staging | Core | Первинний ключ |
|---|---|---|---|
| customers.csv | stg.raw_records | core.customers | customer_id |
| merchants.csv | stg.raw_records | core.merchants | merchant_id |
| products.csv | stg.raw_records | core.products | product_id |
| orders.csv | stg.raw_records | core.orders | order_id |
| order_items.csv | stg.raw_records | core.order_items | order_item_id |

У `stg.raw_records` зберігається повний початковий запис у полі `raw_payload`. У `core` переносяться лише визначені моделлю поля, які пройшли перевірки.

### Правила завантаження
- Перевіряються обов'язкові поля, типи даних, дати, валюти та числові значення.
- Контролюються дублікати первинних ключів і зовнішні ключі.
- Кожен запис отримує статус `accepted`, `rejected` або `duplicate`.
- Причини відхилення зберігаються в `audit.row_results`.
- Інформація про запуск зберігається в `audit.load_runs`.
- Оновлення таблиць `core` виконується транзакційно: у разі помилки зміни відкочуються.

Детальна політика перевірок: `docs/lab02/load_policy.md`.

### Реалізація
SQL-скрипти розташовані в `sql/lab02/`:
- `01_schemas.sql`
- `02_core_tables.sql`
- `03_staging.sql`
- `04_audit.sql`
- `05_validation_checks.sql`

Python-скрипти розташовані в `src/lab02/`:
- `load_data.py` — завантаження CSV у staging;
- `validate_data.py` — функції перевірки значень;
- `process_data.py` — обробка записів, аудит і транзакційне оновлення core.

### Результати завантаження

| Файл | Усього | Accepted | Rejected | Duplicate |
|---|---:|---:|---:|---:|
| customers.csv | 801 | 800 | 0 | 1 |
| merchants.csv | 43 | 42 | 0 | 1 |
| products.csv | 498 | 495 | 2 | 1 |
| orders.csv | 6001 | 5996 | 4 | 1 |
| order_items.csv | 14064 | 14042 | 22 | 0 |
| **Разом** | **21407** | **21375** | **28** | **4** |

Перевірено збіг кількості прийнятих записів і наборів бізнес-ключів із таблицями `core`, відсутність дублікатів первинних ключів та порушень зовнішніх ключів.

Повторне завантаження не змінює результат у `core`. У разі помилки транзакція відкочується, а невдалий запуск фіксується в аудиті.

### Виявлені розбіжності
Під час перевірки грошових сум виявлено 20 замовлень, для яких `total_amount` не відповідає формулі `subtotal_amount + delivery_fee - discount_amount`.

Також виявлено розбіжності між `subtotal_amount` і сумою збережених товарних позицій. Частина з них пов'язана з відхиленням позицій через `MISSING_FK`, частина присутня навіть після врахування відхилених записів.

Початкові значення не виправлялися автоматично.

## Лабораторна робота №4 — Надійне отримання даних

Реалізовано отримання даних із ZIP-архіву та REST API,
збереження raw-відповідей і завантаження до PostgreSQL.

### Локальний запуск

1. Створити Python-середовище та встановити залежності:
   python -m pip install -r requirements-lab04.txt

2. Розмістити файли власного варіанта в data/lab04_variant/.
   Створити .env.lab04 із локальними налаштуваннями
   підключення до PostgreSQL та API-ключем.
   Секретні файли не додавати до Git.

3. Запустити локальний API:
   python tools/lab04/start_api.py

4. В іншому терміналі виконати:
   python src/lab04/main.py check
   python src/lab04/main.py init-db
   python -m pytest -q tests/lab04
   python src/lab04/main.py run
   python src/lab04/main.py verify

Результати виконання: docs/lab04/results.md

## Лабораторна робота №5 — Data Quality

Реалізовано автоматизований контроль якості даних CityFlow для варіанта S04 із використанням контракту cityflow_v1, правил Q01–Q10, журналювання, карантину та транзакційної публікації.

### Середовище

- Python 3.9.6
- PostgreSQL 16.15 (Homebrew)
- psycopg 3.2.10
- pytest 8.4.2

### Підготовка середовища

```bash
source .venv/bin/activate
python -m pip install -r lab05/requirements.txt
export DATABASE_URL='postgresql:///cityflow_s04'
```

### Експорт даних та створення SQL-схем

```bash
python lab05/export_sources.py --student S04 --out runtime/source_01
python lab05/inspect_export.py runtime/source_01
python lab05/run_sql.py lab05/05_schema.sql
```

Для повторного експорту необхідно використовувати новий каталог.

### Запуск pipeline

```bash
python -m pipeline quality --student S04 --input runtime/source_01 --reference-time 2026-09-08T08:00:00Z
```

### Автоматизоване тестування

```bash
python -m pytest -q tests/lab05
```

Результат: 7 passed.

### Перевірка відкату транзакції

```bash
python -m pipeline quality --student S04 --input runtime/source_01 --reference-time 2026-09-08T08:00:00Z --fail-before-commit
```

### Перевірка актуальності даних

```bash
python -m pipeline quality --student S04 --input runtime/source_01 --reference-time 2026-10-15T08:00:00Z
```

### Коди завершення

| Статус | Exit code |
|---|---:|
| PASS | 0 |
| WARN | 0 |
| BLOCKED | 1 |
| FAILED | 1 |

### Результати

Опрацьовано 24336 записів, прийнято 23813, відхилено 523. Підтверджено ідемпотентність, посилальну цілісність, відсутність дублікатів, відповідність сум за валютами та коректність відкату транзакції.

Детальні результати наведено у [docs/lab05/results.md](docs/lab05/results.md).