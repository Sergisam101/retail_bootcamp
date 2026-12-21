select
    date_id,
    cast(sale_date as date)  as sale_date,
    cast(is_holiday as bool) as is_holiday
from {{ source('raw', 'dim_date') }}
