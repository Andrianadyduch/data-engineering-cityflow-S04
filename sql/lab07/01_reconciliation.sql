-- Звірка замовлень за вересень 2025 року
SELECT COUNT(*) AS order_count,
       SUM(total_amount) AS order_amount
FROM dwh.fact_orders
WHERE order_status = 'delivered'
AND currency = 'UAH'
AND (created_at AT TIME ZONE 'Europe/Kyiv')::date
    >= DATE '2025-09-01'
AND (created_at AT TIME ZONE 'Europe/Kyiv')::date
    < DATE '2025-10-01';

SELECT SUM(order_count) AS order_count,
       SUM(order_amount) AS order_amount
FROM analytics.mart_orders_daily
WHERE currency = 'UAH'
AND report_date >= DATE '2025-09-01'
AND report_date < DATE '2025-10-01';

-- Звірка кількості товарів
SELECT
    (SELECT SUM(i.quantity)
     FROM dwh.fact_order_items i
     JOIN dwh.fact_orders o USING (order_id)
     WHERE o.order_status = 'delivered') AS source_units,
    (SELECT SUM(known_units)
     FROM analytics.mart_orders_daily) AS mart_units;

-- Звірка доставок
WITH deliveries AS (
    SELECT delivery_id,
        MIN(occurred_at) FILTER (
            WHERE event_type = 'courier_picked_up'
        ) AS picked_up,
        MAX(occurred_at) FILTER (
            WHERE event_type = 'delivered'
        ) AS delivered
    FROM validated.delivery_events
    GROUP BY delivery_id
)
SELECT COUNT(*) AS total,
    COUNT(*) FILTER (
        WHERE delivered >= picked_up
    ) AS measured,
    COUNT(*) - COUNT(*) FILTER (
        WHERE delivered >= picked_up
    ) AS missing
FROM deliveries;

SELECT SUM(delivery_count) AS total,
       SUM(measured_count) AS measured,
       SUM(missing_duration_count) AS missing
FROM analytics.mart_delivery_daily;

-- Деталізація замовлень продавця
SELECT o.order_id, o.total_amount,
       COUNT(i.order_item_id) AS item_count,
       COALESCE(SUM(i.quantity), 0) AS known_units
FROM dwh.fact_orders o
LEFT JOIN dwh.fact_order_items i USING (order_id)
WHERE o.merchant_key = 34
AND o.currency = 'UAH'
AND o.order_status = 'delivered'
AND (o.created_at AT TIME ZONE 'Europe/Kyiv')::date
    = DATE '2026-09-01'
GROUP BY o.order_id, o.total_amount
ORDER BY o.order_id;

-- Перевірка відсутньої тривалості
SELECT report_date, merchant_key, currency,
       delivery_count, measured_count,
       missing_duration_count, avg_duration_minutes
FROM analytics.mart_delivery_daily
WHERE measured_count = 0
LIMIT 3;
