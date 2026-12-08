WITH source_totals AS (
    SELECT
        DATE_TRUNC('month',
            created_at AT TIME ZONE 'Europe/Kyiv')::date AS month,
        currency,
        COUNT(*) AS order_count,
        SUM(total_amount) AS order_amount
    FROM {{ source('order_source', 'fact_orders') }}
    WHERE order_status = 'delivered'
    GROUP BY 1, 2
),
mart_totals AS (
    SELECT
        DATE_TRUNC('month', report_date)::date AS month,
        currency,
        SUM(order_count) AS order_count,
        SUM(order_amount) AS order_amount
    FROM {{ ref('mart_orders_daily') }}
    GROUP BY 1, 2
)
SELECT *
FROM source_totals s
FULL JOIN mart_totals m USING (month, currency)
WHERE s.order_count IS DISTINCT FROM m.order_count
   OR s.order_amount IS DISTINCT FROM m.order_amount
