WITH daily_deliveries AS (
    SELECT
        (o.created_at AT TIME ZONE 'Europe/Kyiv')::date AS report_date,
        o.merchant_key,
        o.currency,
        COUNT(*) AS delivery_count,
        COUNT(*) FILTER (
            WHERE d.has_valid_duration
        ) AS measured_count,
        COUNT(*) FILTER (
            WHERE NOT d.has_valid_duration
        ) AS missing_duration_count,
        COALESCE(SUM(d.duration_minutes), 0) AS total_duration_minutes,
        AVG(d.duration_minutes) AS avg_duration_minutes
    FROM {{ ref('int_delivery_times') }} d
    JOIN {{ ref('int_orders') }} o
        ON d.order_id = o.order_id
    GROUP BY 1, 2, 3
)

SELECT
    d.report_date,
    d.merchant_key,
    m.merchant_name,
    d.currency,
    d.delivery_count,
    d.measured_count,
    d.missing_duration_count,
    d.total_duration_minutes,
    d.avg_duration_minutes
FROM daily_deliveries d
JOIN {{ source('warehouse', 'dim_merchant') }} m
    ON d.merchant_key = m.merchant_key
