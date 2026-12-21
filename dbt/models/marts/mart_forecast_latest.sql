-- Current 90-day forecast (latest run only), with the same keys as mart_daily_sales.
select
    pr.sale_date,
    st.store_name, st.store_key, st.city, st.city_key,
    p.product_name, p.product_key, p.product_category,
    pr.units_predicted,
    pr.revenue_predicted,
    pr.forecast_origin_date,
    pr.generated_at
from {{ ref('stg_predictions') }} pr
join {{ ref('dim_store') }}   st using (store_key)
join {{ ref('dim_product') }} p  using (product_key)
where pr.is_latest_run
