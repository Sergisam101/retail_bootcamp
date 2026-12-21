-- For every day that already has actual sales, keep the forecast made with the most
-- recent data available before that day (the shortest horizon). Measures model accuracy.
with forecasts as (
    select
        pr.*,
        date_diff(pr.sale_date, pr.forecast_origin_date, day) as horizon_days
    from {{ ref('stg_predictions') }} pr
    where pr.sale_date > pr.forecast_origin_date
    qualify row_number() over (
        partition by pr.sale_date, pr.store_key, pr.product_key
        order by pr.forecast_origin_date desc, pr.generated_at desc
    ) = 1
)
select
    a.sale_date,
    a.store_name,
    a.store_key,
    a.city,
    a.city_key,
    a.product_name,
    a.product_key,
    a.product_category,
    fc.forecast_origin_date,
    fc.horizon_days,
    a.units_sold                                  as units_actual,
    fc.units_predicted,
    fc.units_predicted - a.units_sold             as error_units,
    abs(fc.units_predicted - a.units_sold)        as abs_error_units,
    safe_divide(abs(fc.units_predicted - a.units_sold), a.units_sold) as abs_pct_error,
    a.net_revenue                                 as revenue_actual,
    fc.revenue_predicted
from {{ ref('mart_daily_sales') }} a
join forecasts fc
  on  fc.sale_date   = a.sale_date
  and fc.store_key   = a.store_key
  and fc.product_key = a.product_key
