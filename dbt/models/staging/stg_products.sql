select
    product_id,
    lower(trim(product_name))             as product_name,
    {{ normalize_text('product_name') }}  as product_key,
    lower(trim(category))                 as product_category,
    cast(unit_price as float64)           as unit_price
from {{ source('raw', 'dim_product') }}
