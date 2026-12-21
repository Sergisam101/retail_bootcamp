-- Older runs (v1) have no forecast_origin_date column; it is inferred as the day
-- before the first predicted date of each run (runs are identified by generated_at).
{%- set has_origin = false -%}
{%- if execute -%}
    {%- set cols = adapter.get_columns_in_relation(source('raw', 'prediction_sales')) | map(attribute='name') | list -%}
    {%- set has_origin = 'forecast_origin_date' in cols -%}
{%- endif %}

select
    cast(sale_date as date)               as sale_date,
    {{ normalize_text('store_name') }}    as store_key,
    {{ normalize_text('product_name') }}  as product_key,
    cast(total_units_predicted as int64)  as units_predicted,
    cast(total_revenue as float64)        as revenue_predicted,
    generated_at = max(generated_at) over ()  as is_latest_run,
    generated_at,
    coalesce(
        {% if has_origin %}cast(forecast_origin_date as date),{% endif %}
        date_sub(min(cast(sale_date as date)) over (partition by generated_at), interval 1 day)
    ) as forecast_origin_date
from {{ source('raw', 'prediction_sales') }}
