SELECT
    order_item_id,
    order_id,
    product_key,
    quantity,
    line_total,
    currency
FROM {{ source('warehouse', 'fact_order_items') }}
