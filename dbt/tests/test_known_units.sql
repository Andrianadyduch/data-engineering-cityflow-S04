WITH expected AS (
    SELECT COALESCE(SUM(i.quantity), 0) AS units
    FROM {{ source('warehouse', 'fact_order_items') }} i
    JOIN {{ source('order_source', 'fact_orders') }} o
        ON i.order_id = o.order_id
    WHERE o.order_status = 'delivered'
),
actual AS (
    SELECT COALESCE(SUM(known_units), 0) AS units
    FROM {{ ref('mart_orders_daily') }}
)
SELECT expected.units AS expected_units,
       actual.units AS actual_units
FROM expected CROSS JOIN actual
WHERE expected.units <> actual.units
