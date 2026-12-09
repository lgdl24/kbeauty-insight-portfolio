select day,brand,code,currency,count(*) as observations,min(price) as min_price,
       median(price) as median_price,max(price) as max_price,
       count(*) filter(where discounted) as discounted_observations
from {{ source('public','prices') }}
group by day,brand,code,currency
