-- Exclusive products are sold in a single city (business rule from the generator).
select
    *,
    case product_key
        when 'leche de soya'   then 'la paz'
        when 'jugo multifruta' then 'cochabamba'
        when 'te helado'       then 'santa cruz'
    end as exclusive_city
from {{ ref('stg_products') }}
