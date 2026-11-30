import os
import uuid
import psycopg
from psycopg.types.json import Jsonb
from pipeline.validation import parse_amount

# Підключення до PostgreSQL
def connect():
    return psycopg.connect(os.environ["DATABASE_URL"])

# Реєстрація нового запуску
def start_run(student_id, reference_time, manifest, scope="project"):
    run_id = uuid.uuid4()

    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO quality.runs (
                    run_id,
                    student_id,
                    scope,
                    reference_time,
                    contract_version,
                    status,
                    source_manifest
                )
                VALUES (%s, %s, %s, %s, %s, 'RUNNING', %s)
            """, (
                run_id,
                student_id,
                scope,
                reference_time,
                "cityflow_v1",
                Jsonb(manifest)
            ))

    return run_id

# Оновлення статусу запуску
def finish_run(cur, run_id, status, error_code=None):
    cur.execute("""
        UPDATE quality.runs
        SET status = %s,
            finished_at = clock_timestamp(),
            error_code = %s
        WHERE run_id = %s
    """, (status, error_code, run_id))

# Збереження рішень щодо кожного запису
def save_decisions(cur, run_id, results):
    for entity, decisions in results.items():

        rows = [
            (
                run_id,
                row["source_name"],
                row["source_row_no"],
                str(row["business_key"])
                if row["business_key"] is not None else None,
                row["decision"],
                Jsonb(row["reason_codes"])
            )
            for row in decisions
        ]

        cur.executemany("""
            INSERT INTO quality.row_decisions (
                run_id,
                source_name,
                source_row_no,
                business_key,
                decision,
                reason_codes
            )
            VALUES (%s, %s, %s, %s, %s, %s)
        """, rows)

# Збереження відхилених записів
def save_quarantine(cur, run_id, results):
    for entity, decisions in results.items():

        rows = [
            (
                run_id,
                row["source_name"],
                row["source_row_no"],
                Jsonb(row["payload"]),
                Jsonb(row["reason_codes"])
            )
            for row in decisions
            if row["decision"] == "rejected"
        ]

        cur.executemany("""
            INSERT INTO quarantine.records (
                run_id,
                source_name,
                source_row_no,
                payload,
                reason_codes
            )
            VALUES (%s, %s, %s, %s, %s)
        """, rows)

# Збереження результатів правил Q01-Q10
def save_rule_results(cur, run_id, rules):
    rows = [
        (
            run_id,
            rule["rule_id"],
            rule["severity"],
            rule["failed_count"],
            Jsonb(rule.get("details", {}))
        )
        for rule in rules
    ]

    cur.executemany("""
        INSERT INTO quality.rule_results (
            run_id,
            rule_id,
            severity,
            failed_count,
            details
        )
        VALUES (%s, %s, %s, %s, %s)
    """, rows)

# Отримання лише прийнятих записів
def accepted_records(decisions):
    return [
        row["payload"]
        for row in decisions
        if row["decision"] == "accepted"
    ]

# Публікація прийнятих замовлень
def publish_orders(cur, run_id, decisions):
    rows = [
        (
            row["order_id"],
            row["customer_id"],
            row["merchant_id"],
            row["created_at"],
            row["order_status"],
            row["currency"],
            parse_amount(row["subtotal_amount"]),
            parse_amount(row["delivery_fee"]),
            parse_amount(row["discount_amount"]),
            parse_amount(row["total_amount"]),
            run_id
        )
        for row in accepted_records(decisions)
    ]

    cur.executemany("""
        INSERT INTO validated.orders (
            order_id,
            customer_id,
            merchant_id,
            created_at,
            order_status,
            currency,
            subtotal_amount,
            delivery_fee,
            discount_amount,
            total_amount,
            quality_run_id
        )
        VALUES (
            %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s
        )
    """, rows)

# Публікація прийнятих позицій замовлень
def publish_items(cur, run_id, decisions):
    rows = [
        (
            row["order_item_id"],
            row["order_id"],
            row["product_id"],
            row["quantity"],
            parse_amount(row["unit_price"]),
            parse_amount(row["line_discount"]),
            parse_amount(row["line_total"]),
            row["currency"],
            run_id
        )
        for row in accepted_records(decisions)
    ]

    cur.executemany("""
        INSERT INTO validated.order_items (
            order_item_id,
            order_id,
            product_id,
            quantity,
            unit_price,
            line_discount,
            line_total,
            currency,
            quality_run_id
        )
        VALUES (
            %s, %s, %s, %s, %s,
            %s, %s, %s, %s
        )
    """, rows)

# Публікація прийнятих подій доставки
def publish_events(cur, run_id, decisions):
    rows = [
        (
            row["event_id"],
            row["delivery_id"],
            row["order_id"],
            row["event_type"],
            row["occurred_at"],
            row["available_at"],
            row.get("courier_id"),
            row.get("service_zone_id"),
            row["payload_version"],
            Jsonb(row),
            run_id
        )
        for row in accepted_records(decisions)
    ]

    cur.executemany("""
        INSERT INTO validated.delivery_events (
            event_id,
            delivery_id,
            order_id,
            event_type,
            occurred_at,
            available_at,
            courier_id,
            service_zone_id,
            payload_version,
            payload,
            quality_run_id
        )
        VALUES (
            %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s
        )
    """, rows)

# Заміна попереднього validated-набору
def publish_validated(cur, run_id, results):

    # Спочатку видаляємо дочірні записи
    cur.execute("DELETE FROM validated.delivery_events")
    cur.execute("DELETE FROM validated.order_items")
    cur.execute("DELETE FROM validated.orders")

    # Спочатку додаємо батьківські записи
    publish_orders(cur, run_id, results["orders"])
    publish_items(cur, run_id, results["order_items"])
    publish_events(cur, run_id, results["delivery_events"])


# Збереження результатів в одній транзакції
def save_run(
    run_id,
    results,
    rules,
    status,
    scope="project",
    fail_before_commit=False,
    error_code=None
):
    if status not in {"PASS", "WARN", "BLOCKED"}:
        raise ValueError("Invalid final status")

    try:
        with connect() as conn:
            with conn.cursor() as cur:

                save_decisions(cur, run_id, results)
                save_quarantine(cur, run_id, results)
                save_rule_results(cur, run_id, rules)

                if scope == "project" and status in {"PASS", "WARN"}:
                    publish_validated(cur, run_id, results)

                finish_run(cur, run_id, status, error_code)

                # Штучний збій для перевірки rollback
                if fail_before_commit:
                    raise RuntimeError("SIMULATED_FAILURE")

        return status

    except Exception:
        mark_failed(
            run_id,
            "SIMULATED_FAILURE"
            if fail_before_commit else "DATABASE_ERROR"
        )
        raise

# Реєстрація невдалого запуску окремою транзакцією
def mark_failed(run_id, error_code):
    with connect() as conn:
        with conn.cursor() as cur:
            finish_run(cur, run_id, "FAILED", error_code)