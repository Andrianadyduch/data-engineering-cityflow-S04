-- Order keys: source minus warehouse
SELECT order_id FROM validated.orders
EXCEPT ALL
SELECT order_id FROM dwh.fact_orders;

-- Order keys: warehouse minus source
SELECT order_id FROM dwh.fact_orders
EXCEPT ALL
SELECT order_id FROM validated.orders;

-- Item keys: source minus warehouse
SELECT order_item_id FROM validated.order_items
EXCEPT ALL
SELECT order_item_id FROM dwh.fact_order_items;

-- Item keys: warehouse minus source
SELECT order_item_id FROM dwh.fact_order_items
EXCEPT ALL
SELECT order_item_id FROM validated.order_items;

-- Order amount reconciliation
WITH source AS (
    SELECT currency, SUM(total_amount) AS amount
    FROM validated.orders
    GROUP BY currency
),
warehouse AS (
    SELECT currency, SUM(total_amount) AS amount
    FROM dwh.fact_orders
    GROUP BY currency
)
SELECT
    COALESCE(s.currency, w.currency) AS currency,
    s.amount AS source_amount,
    w.amount AS warehouse_amount,
    COALESCE(w.amount, 0) -
    COALESCE(s.amount, 0) AS difference
FROM source s
FULL JOIN warehouse w USING (currency)
ORDER BY currency;

-- Item amount reconciliation
WITH source AS (
    SELECT currency, SUM(line_total) AS amount
    FROM validated.order_items
    GROUP BY currency
),
warehouse AS (
    SELECT currency, SUM(line_total) AS amount
    FROM dwh.fact_order_items
    GROUP BY currency
)
SELECT
    COALESCE(s.currency, w.currency) AS currency,
    s.amount AS source_amount,
    w.amount AS warehouse_amount,
    COALESCE(w.amount, 0) -
    COALESCE(s.amount, 0) AS difference
FROM source s
FULL JOIN warehouse w USING (currency)
ORDER BY currency;
