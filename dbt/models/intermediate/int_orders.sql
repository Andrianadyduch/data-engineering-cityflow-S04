{{ config(
    materialized='incremental',
    unique_key='order_id',
    incremental_strategy='delete+insert'
) }}

SELECT *
FROM {{ ref('stg_orders') }}

{% if is_incremental() %}
WHERE warehouse_modified_at >= (
    SELECT COALESCE(
        MAX(warehouse_modified_at),
        '-infinity'::timestamptz
    )
    FROM {{ this }}
)
{% endif %}
