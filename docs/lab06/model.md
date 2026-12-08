# CityFlow Data Warehouse — S04

## Grain and keys

| Table | Grain | Primary key |
|---|---|---|
| dim_customer | One customer version | customer_key |
| dim_merchant | One merchant | merchant_key |
| dim_product | One current product | product_key |
| dim_date | One calendar date | date_key |
| fact_orders | One accepted order | order_id |
| fact_order_items | One accepted order item | order_item_id |

## Model rules

- Customer, merchant and product dimensions use surrogate keys.
- Customer city changes are handled using SCD Type 2.
- Product price and activity changes use SCD Type 1.
- Calendar dates use the Europe/Kyiv time zone.
- Historical sales prices are taken from validated.order_items.
- Order amounts are taken from validated.orders.
- Currency totals are reconciled separately.
- Orders without items remain in fact_orders.
- Unknown cities are stored as NULL.

## Historical assumption

The initial customer version starts at -infinity.
The initial snapshot is assumed to describe earlier history.
Actual historical cities cannot be reconstructed without
previous source versions.

Customer validity intervals are [valid_from, valid_to).
