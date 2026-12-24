-- Business rule: city-exclusive products must never appear in other cities.
-- Reads a single model so the test runs right after mart_daily_sales is built.
select sale_date, city_key, product_key, exclusive_city
from {{ ref('mart_daily_sales') }}
where exclusive_city is not null
  and city_key != exclusive_city
