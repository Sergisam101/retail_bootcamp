select
    date_id,
    sale_date,
    is_holiday,
    -- Same encoding the XGBoost models were trained with (pandas: Monday = 0)
    mod(extract(dayofweek from sale_date) + 5, 7)            as day_of_week_num,
    format_date('%A', sale_date)                             as day_of_week,
    extract(dayofweek from sale_date) in (1, 7)              as is_weekend,
    extract(day from sale_date)                              as day_of_month,
    extract(isoweek from sale_date)                          as week_of_year,
    extract(month from sale_date)                            as month,
    extract(quarter from sale_date)                          as quarter,
    extract(year from sale_date)                             as year,
    date_trunc(sale_date, month)                             as month_start,
    coalesce(lead(is_holiday) over (order by sale_date), false) as is_pre_holiday
from {{ ref('stg_dates') }}
