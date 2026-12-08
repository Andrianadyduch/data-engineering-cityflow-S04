WITH boundary AS (
    SELECT valid_from AS change_time
    FROM dwh.dim_customer
    WHERE customer_id = 'S04-C000049'
      AND is_current = true
)
SELECT p.test_case, p.ts,
       c.customer_key, c.city
FROM boundary b
CROSS JOIN LATERAL (
    VALUES
        (1, 'Before', b.change_time - INTERVAL '1 microsecond'),
        (2, 'Exactly', b.change_time),
        (3, 'After', b.change_time + INTERVAL '1 microsecond')
) AS p(n, test_case, ts)
JOIN dwh.dim_customer c
    ON c.customer_id = 'S04-C000049'
    AND p.ts >= c.valid_from
    AND p.ts < COALESCE(
        c.valid_to, 'infinity'::timestamptz
    )
ORDER BY p.n;
