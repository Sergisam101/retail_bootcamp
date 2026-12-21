-- Grain: one row per (sale_id, product_id).
-- The generator can pick the same product twice in a ticket, so lines are collapsed here.
select
    sale_id,
    cast(sale_date as date)              as sale_date,
    store_id,
    product_id,
    sum(units_sold)                      as units_sold,
    max(cast(discount_pct as float64))   as discount_pct
from {{ source('raw', 'historical_sales') }}
group by 1, 2, 3, 4
