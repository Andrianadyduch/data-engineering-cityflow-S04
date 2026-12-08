import os
from pathlib import Path

import psycopg

from pipeline.scd import (
    apply_product_changes,
    apply_customer_changes,
)


def reconcile(cur):
    path = Path("sql/lab06/02_reconciliation.sql")

    cur.execute(
        path.read_text(encoding="utf-8"),
        prepare=False
    )

    index = 0

    while True:
        if cur.description:
            rows = cur.fetchall()

            if index < 4:
                if rows:
                    raise RuntimeError(
                        f"Key mismatch: {rows[:5]}"
                    )
            else:
                for row in rows:
                    if row[1] is None or row[2] is None or row[3] != 0:
                        raise RuntimeError(
                            f"Amount mismatch: {row}"
                        )

            index += 1

        if not cur.nextset():
            break

    if index != 6:
        raise RuntimeError("Incomplete reconciliation")


def run_warehouse(args):
    database_url = os.environ.get("DATABASE_URL")

    if not database_url:
        print("Set DATABASE_URL first")
        return 1

    try:
        with psycopg.connect(database_url) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"
                )

                cur.execute(
                    "SELECT pg_advisory_xact_lock(6004)"
                )

                baseline = Path(
                    "sql/lab06/01_baseline.sql"
                ).read_text(encoding="utf-8")

                cur.execute(baseline, prepare=False)

                if args.changes:
                    apply_product_changes(cur, args.changes)
                    apply_customer_changes(cur, args.changes)

                    cur.execute(baseline, prepare=False)

                reconcile(cur)

                tables = [
                    "dim_customer",
                    "dim_merchant",
                    "dim_product",
                    "dim_date",
                    "fact_orders",
                    "fact_order_items",
                ]

                print("CITYFLOW WAREHOUSE")
                print("Student:", args.student)

                for table in tables:
                    cur.execute(
                        f"SELECT count(*) FROM dwh.{table}"
                    )

                    count = cur.fetchone()[0]
                    print(f"{table}: {count}")

        print("Reconciliation: PASS")
        print("Status: SUCCESS")

        return 0

    except Exception as error:
        print("Status: FAILED")
        print("Error:", error)
        return 1
