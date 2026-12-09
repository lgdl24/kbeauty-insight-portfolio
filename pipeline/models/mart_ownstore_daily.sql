-- Brand official stores, one row per store, product and snapshot day.
-- review_count is the aggregate number a page displays; its change is not a count of new reviews.
select day, store, product_no, kind, name, price, sale_price, list_price_known,
       case when list_price_known and price > 0 then round(100.0 * (price - sale_price) / price, 1) end as discount_pct,
       in_stock, rating, review_count,
       sale_price - lag(sale_price) over (partition by store, product_no order by day) as sale_price_change,
       review_count - lag(review_count) over (partition by store, product_no order by day) as displayed_review_count_change,
       url
from {{ source('public','ownstore') }}
