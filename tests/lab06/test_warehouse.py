import os
from pathlib import Path

import psycopg
import pytest


@pytest.fixture
def db():
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        with conn.cursor() as cur:
            yield cur


def test_order_count(db):
    db.execute("""
        SELECT
            (SELECT COUNT(*) FROM validated.orders),
            (SELECT COUNT(*) FROM dwh.fact_orders)
    """)
    source, warehouse = db.fetchone()
    assert source == warehouse
    assert source > 0


def test_item_count(db):
    db.execute("""
        SELECT
            (SELECT COUNT(*) FROM validated.order_items),
            (SELECT COUNT(*) FROM dwh.fact_order_items)
    """)
    source, warehouse = db.fetchone()
    assert source == warehouse
    assert source > 0


def test_reconciliation(db):
    db.execute(
        Path("sql/lab06/02_reconciliation.sql").read_text(),
        prepare=False
    )

    for index in range(6):
        rows = db.fetchall()

        if index < 4:
            assert rows == []
        else:
            assert rows
            assert all(
                row[1] is not None
                and row[2] is not None
                and row[3] == 0
                for row in rows
            )

        if index < 5:
            assert db.nextset()


def test_scd_integrity(db):
    db.execute(
        Path("lab06/06_check_scd.sql").read_text(),
        prepare=False
    )

    for index in range(3):
        assert db.fetchall() == []

        if index < 2:
            assert db.nextset()


def test_scd_boundary(db):
    db.execute(
        Path("sql/lab06/03_scd_checks.sql").read_text()
    )

    rows = db.fetchall()

    assert len(rows) == 3
    assert rows[0][2] != rows[1][2]
    assert rows[1][2] == rows[2][2]


def test_historical_prices(db):
    db.execute("""
        SELECT COUNT(*)
        FROM dwh.fact_order_items f
        JOIN validated.order_items v USING (order_item_id)
        WHERE f.unit_price IS DISTINCT FROM v.unit_price
           OR f.line_discount IS DISTINCT FROM v.line_discount
           OR f.line_total IS DISTINCT FROM v.line_total
    """)

    assert db.fetchone()[0] == 0


def test_customer_history(db):
    db.execute("""
        SELECT COUNT(*)
        FROM dwh.dim_customer
        WHERE is_current = false
    """)

    assert db.fetchone()[0] == 6
