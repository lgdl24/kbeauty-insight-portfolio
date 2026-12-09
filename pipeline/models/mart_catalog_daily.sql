select day, brand, count(distinct code) as matched_products,
       count(*) filter(where source_created is not null and to_timestamp(source_created)::date=day) as source_created_on_day
from {{ source('public','catalog') }}
group by day,brand
