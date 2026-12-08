INSERT INTO dwh.dim_merchant (
    merchant_id, merchant_name, city
)
SELECT merchant_id, merchant_name, city
FROM core.merchants
ON CONFLICT (merchant_id) DO NOTHING;


INSERT INTO dwh.dim_product (
    product_id, merchant_id, product_name,
    unit_price_uah, is_active
)
SELECT product_id, merchant_id, product_name,
       unit_price_uah, is_active
FROM core.products
ON CONFLICT (product_id) DO NOTHING;


INSERT INTO dwh.dim_customer (
    customer_id, full_name, city,
    valid_from, valid_to, is_current
)
SELECT c.customer_id, c.full_name, c.city,
       '-infinity'::timestamptz, NULL, true
FROM core.customers c
WHERE NOT EXISTS (
    SELECT 1
    FROM dwh.dim_customer d
    WHERE d.customer_id = c.customer_id
);


INSERT INTO dwh.dim_date (
    date_key, calendar_year,
    calendar_month, day_of_month
)
SELECT d::date,
       EXTRACT(YEAR FROM d)::integer,
       EXTRACT(MONTH FROM d)::integer,
       EXTRACT(DAY FROM d)::integer
FROM generate_series(
    (SELECT MIN(
        (created_at AT TIME ZONE 'Europe/Kyiv')::date
    ) FROM validated.orders)::timestamp,
    (SELECT MAX(
        (created_at AT TIME ZONE 'Europe/Kyiv')::date
    ) FROM validated.orders)::timestamp,
    INTERVAL '1 day'
) AS dates(d)
ON CONFLICT (date_key) DO NOTHING;

-- Validate dimension mappings
DO $$
DECLARE
    bad_id text;
BEGIN
    SELECT o.order_id INTO bad_id
    FROM validated.orders o
    LEFT JOIN dwh.dim_customer c
        ON o.customer_id = c.customer_id
        AND o.created_at >= c.valid_from
        AND o.created_at < COALESCE(
            c.valid_to, 'infinity'::timestamptz
        )
    LEFT JOIN dwh.dim_merchant m
        ON o.merchant_id = m.merchant_id
    GROUP BY o.order_id
    HAVING count(c.customer_key) <> 1
        OR count(m.merchant_key) <> 1
    LIMIT 1;

    IF FOUND THEN
        RAISE EXCEPTION 'Invalid order mapping: %', bad_id;
    END IF;

    SELECT i.order_item_id INTO bad_id
    FROM validated.order_items i
    LEFT JOIN dwh.dim_product p
        ON i.product_id = p.product_id
    WHERE p.product_key IS NULL
    LIMIT 1;

    IF FOUND THEN
        RAISE EXCEPTION 'Unknown product for item: %', bad_id;
    END IF;
END $$;


-- Load order facts
INSERT INTO dwh.fact_orders AS f (
    order_id, customer_key, merchant_key,
    date_key, created_at, order_status,
    currency, subtotal_amount, delivery_fee,
    discount_amount, total_amount,
    warehouse_modified_at
)
SELECT
    o.order_id,
    c.customer_key,
    m.merchant_key,
    (o.created_at AT TIME ZONE 'Europe/Kyiv')::date,
    o.created_at,
    o.order_status,
    o.currency,
    o.subtotal_amount,
    o.delivery_fee,
    o.discount_amount,
    o.total_amount,
    now()
FROM validated.orders o
JOIN dwh.dim_customer c
    ON o.customer_id = c.customer_id
    AND o.created_at >= c.valid_from
    AND o.created_at < COALESCE(
        c.valid_to, 'infinity'::timestamptz
    )
JOIN dwh.dim_merchant m
    ON o.merchant_id = m.merchant_id
ON CONFLICT (order_id) DO UPDATE SET
    customer_key = EXCLUDED.customer_key,
    merchant_key = EXCLUDED.merchant_key,
    date_key = EXCLUDED.date_key,
    created_at = EXCLUDED.created_at,
    order_status = EXCLUDED.order_status,
    currency = EXCLUDED.currency,
    subtotal_amount = EXCLUDED.subtotal_amount,
    delivery_fee = EXCLUDED.delivery_fee,
    discount_amount = EXCLUDED.discount_amount,
    total_amount = EXCLUDED.total_amount,
    warehouse_modified_at = now()
WHERE ROW(
    f.customer_key, f.merchant_key,
    f.date_key, f.created_at,
    f.order_status, f.currency,
    f.subtotal_amount, f.delivery_fee,
    f.discount_amount, f.total_amount
) IS DISTINCT FROM ROW(
    EXCLUDED.customer_key, EXCLUDED.merchant_key,
    EXCLUDED.date_key, EXCLUDED.created_at,
    EXCLUDED.order_status, EXCLUDED.currency,
    EXCLUDED.subtotal_amount, EXCLUDED.delivery_fee,
    EXCLUDED.discount_amount, EXCLUDED.total_amount
);


-- Load order item facts
INSERT INTO dwh.fact_order_items AS f (
    order_item_id, order_id,
    customer_key, merchant_key,
    product_key, date_key,
    quantity, unit_price,
    line_discount, line_total, currency
)
SELECT
    i.order_item_id,
    i.order_id,
    o.customer_key,
    o.merchant_key,
    p.product_key,
    o.date_key,
    i.quantity,
    i.unit_price,
    i.line_discount,
    i.line_total,
    i.currency
FROM validated.order_items i
JOIN dwh.fact_orders o
    ON i.order_id = o.order_id
JOIN dwh.dim_product p
    ON i.product_id = p.product_id
ON CONFLICT (order_item_id) DO UPDATE SET
    order_id = EXCLUDED.order_id,
    customer_key = EXCLUDED.customer_key,
    merchant_key = EXCLUDED.merchant_key,
    product_key = EXCLUDED.product_key,
    date_key = EXCLUDED.date_key,
    quantity = EXCLUDED.quantity,
    unit_price = EXCLUDED.unit_price,
    line_discount = EXCLUDED.line_discount,
    line_total = EXCLUDED.line_total,
    currency = EXCLUDED.currency
WHERE ROW(
    f.order_id, f.customer_key, f.merchant_key,
    f.product_key, f.date_key, f.quantity,
    f.unit_price, f.line_discount,
    f.line_total, f.currency
) IS DISTINCT FROM ROW(
    EXCLUDED.order_id, EXCLUDED.customer_key,
    EXCLUDED.merchant_key, EXCLUDED.product_key,
    EXCLUDED.date_key, EXCLUDED.quantity,
    EXCLUDED.unit_price, EXCLUDED.line_discount,
    EXCLUDED.line_total, EXCLUDED.currency
);
