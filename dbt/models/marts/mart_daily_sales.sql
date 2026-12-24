{{
  config(
    partition_by={'field': 'sale_date', 'data_type': 'date', 'granularity': 'month'},
    cluster_by=['city_key', 'store_key', 'product_key'],
  )
}}
-- Grain: one row per date x store x product. Main table for the dashboard and the GenAI agent.
select
    f.sale_date,
    d.day_of_week,
    d.day_of_week_num,
    d.is_weekend,
    d.is_holiday,
    d.is_pre_holiday,
    d.month,
    d.year,
    st.store_id,
    st.store_name,
    st.store_key,
    st.city,
    st.city_key,
    p.product_id,
    p.product_name,
    p.product_key,
    p.product_category,
    p.unit_price,
    p.exclusive_city,
    max(f.discount_pct)               as discount_pct,
    logical_or(f.has_discount)        as has_discount,
    count(distinct f.sale_id)         as tickets,
    sum(f.units_sold)                 as units_sold,
    sum(f.gross_revenue)              as gross_revenue,
    sum(f.discount_amount)            as discount_amount,
    sum(f.net_revenue)                as net_revenue
from {{ ref('fct_sales') }} f
join {{ ref('dim_store') }}   st using (store_id)
join {{ ref('dim_product') }} p  using (product_id)
join {{ ref('dim_date') }}    d  using (sale_date)
group by 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19
