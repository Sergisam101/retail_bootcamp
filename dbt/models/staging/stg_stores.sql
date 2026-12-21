select
    store_id,
    lower(trim(store_name))         as store_name,
    {{ normalize_text('store_name') }} as store_key,
    lower(trim(city))               as city,
    {{ normalize_text('city') }}    as city_key
from {{ source('raw', 'dim_store') }}
