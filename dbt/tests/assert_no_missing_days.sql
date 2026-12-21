-- Every calendar day between the first and last sale must have sales (detects failed loads).
with bounds as (
    select min(sale_date) as first_day, max(sale_date) as last_day from {{ ref('fct_sales') }}
),
calendar as (
    select day from bounds, unnest(generate_date_array(first_day, last_day)) as day
),
loaded as (
    select distinct sale_date from {{ ref('fct_sales') }}
)
select c.day as missing_day
from calendar c
left join loaded l on l.sale_date = c.day
where l.sale_date is null
