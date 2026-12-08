SELECT *
FROM {{ ref('mart_delivery_daily') }}
WHERE delivery_count <>
      measured_count + missing_duration_count
