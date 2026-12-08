WITH daily_orders AS (
    SELECT
        (o.created_at AT TIME ZONE 'Europe/Kyiv')::date AS report_date,
        o.merchant_key,
        o.currency,
        COUNT(*) AS order_count,
        SUM(o.total_amount) AS order_amount,
        ROUND(AVG(o.total_amount), 2) AS avg_order_amount,
        SUM(COALESCE(i.known_units, 0)) AS known_units,
        COUNT(*) FILTER (
            WHERE i.order_id IS NULL
        ) AS orders_without_items
    FROM {{ ref('int_orders') }} o
    LEFT JOIN {{ ref('int_items_by_order') }} i
        ON o.order_id = i.order_id
    WHERE o.order_status = 'delivered'
    GROUP BY 1, 2, 3
)

SELECT
    d.report_date,
    d.merchant_key,
    m.merchant_name,
    d.currency,
    d.order_count,
    d.order_amount,
    d.avg_order_amount,
    d.known_units,
    d.orders_without_items
FROM daily_orders d
JOIN {{ source('warehouse', 'dim_merchant') }} m
    ON d.merchant_key = m.merchant_key
