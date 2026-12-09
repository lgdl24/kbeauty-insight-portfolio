select 'wiki' as source, topic as item, day
from {{ source('public','wiki') }}
group by topic,day having count(*)<>1 or min(views)<0 or min(views) is null
union all
select 'catalog',code,day from {{ source('public','catalog') }}
group by brand,code,day having count(*)<>1 or min(name) is null
union all
select 'prices',cast(id as varchar),min(day) from {{ source('public','prices') }}
group by id having count(*)<>1 or min(price)<0 or min(price) is null
union all
select 'product_html',code,day from {{ source('public','product_html') }}
group by code,day having count(*)<>1 or min(name) is null or min(title) is null
union all
select 'ownstore',store||':'||product_no,day from {{ source('public','ownstore') }}
group by store,product_no,day having count(*)<>1 or min(name) is null or min(price)<=0 or min(sale_price)<=0 or min(sale_price)>max(price)
   or min(rating)<0 or max(rating)>5 or min(review_count)<0
