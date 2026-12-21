{{
  config(
    materialized='incremental',
    incremental_strategy='insert_overwrite',
    partition_by={'field': 'sale_date', 'data_type': 'date', 'granularity': 'day'},
    cluster_by=['store_id', 'product_id'],
  )
}}
-- Grain: one product line per ticket. Incremental: only the last N days are rebuilt.
select
    s.sale_id,
    s.sale_date,
    s.store_id,
    s.product_id,
    s.units_sold,
    s.discount_pct,
    s.discount_pct > 0                                   as has_discount,
    p.unit_price,
    s.units_sold * p.unit_price                          as gross_revenue,
    s.units_sold * p.unit_price * s.discount_pct         as discount_amount,
    s.units_sold * p.unit_price * (1 - s.discount_pct)   as net_revenue,
    concat(s.sale_id, '|', s.product_id)                 as sale_line_id
from {{ ref('stg_sales') }} s
left join {{ ref('stg_products') }} p using (product_id)
{% if is_incremental() %}
where s.sale_date >= date_sub(
    (select max(sale_date) from {{ this }}),
    interval {{ var('incremental_lookback_days') }} day
)
{% endif %}
