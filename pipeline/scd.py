import csv
from pathlib import Path
from datetime import datetime


def read_changes(directory, filename):
    path = Path(directory) / filename

    with path.open(encoding="utf-8-sig") as file:
        rows = list(csv.DictReader(file))

    return sorted(
        rows,
        key=lambda row: datetime.fromisoformat(
            row["updated_at"].replace("Z", "+00:00")
        )
    )


def apply_product_changes(cur, directory):
    updated = 0
    skipped = 0
    unknown = []

    for row in read_changes(directory, "products_delta.csv"):
        product_id = row["product_id"]

        cur.execute("""
            SELECT product_key
            FROM dwh.dim_product
            WHERE product_id = %s
        """, (product_id,))

        if cur.fetchone() is None:
            unknown.append(product_id)
            continue

        cur.execute("""
            UPDATE dwh.dim_product
            SET unit_price_uah = %s,
                is_active = %s,
                source_version_at = %s
            WHERE product_id = %s
              AND source_version_at < %s::timestamptz
        """, (
            row["unit_price_uah"],
            row["is_active"].lower() == "true",
            row["updated_at"],
            product_id,
            row["updated_at"]
        ))

        if cur.rowcount:
            updated += 1
        else:
            skipped += 1

    print("SCD1 updated:", updated)
    print("SCD1 skipped:", skipped)
    print("SCD1 unknown products:", unknown)


def apply_customer_changes(cur, directory):
    created = 0
    skipped = 0
    deferred = []

    for row in read_changes(directory, "customers_delta.csv"):
        customer_id = row["customer_id"]
        city = row["city"].strip() or None
        updated_at = row["updated_at"]

        cur.execute("""
            SELECT city IS NOT DISTINCT FROM %s
            FROM dwh.dim_customer
            WHERE customer_id = %s
              AND valid_from = %s::timestamptz
        """, (city, customer_id, updated_at))

        existing = cur.fetchone()

        if existing is not None:
            if not existing[0]:
                raise RuntimeError(
                    f"Conflicting customer version: {customer_id}"
                )

            skipped += 1
            continue

        cur.execute("""
            SELECT customer_key,
                   full_name,
                   city IS NOT DISTINCT FROM %s,
                   valid_from >= %s::timestamptz
            FROM dwh.dim_customer
            WHERE customer_id = %s
              AND is_current = true
            FOR UPDATE
        """, (city, updated_at, customer_id))

        current = cur.fetchone()

        if current is None:
            deferred.append((customer_id, "UNKNOWN_CUSTOMER"))
            continue

        customer_key, full_name, same_city, older = current

        if older:
            deferred.append((customer_id, "LATE_CHANGE"))
            continue

        if same_city:
            skipped += 1
            continue

        cur.execute("""
            UPDATE dwh.dim_customer
            SET valid_to = %s,
                is_current = false
            WHERE customer_key = %s
        """, (updated_at, customer_key))

        cur.execute("""
            INSERT INTO dwh.dim_customer (
                customer_id, full_name, city,
                valid_from, valid_to, is_current
            )
            VALUES (%s, %s, %s, %s, NULL, true)
        """, (
            customer_id,
            full_name,
            city,
            updated_at
        ))

        created += 1

    print("SCD2 new versions:", created)
    print("SCD2 skipped:", skipped)
    print("SCD2 deferred:", deferred)
