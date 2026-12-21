-- Business rule: city-exclusive products must never appear in other cities.
select d.sale_date, d.city_key, d.product_key
from {{ ref('mart_daily_sales') }} d
join {{ ref('dim_product') }} p using (product_id)
where p.exclusive_city is not null
  and d.city_key != p.exclusive_city
