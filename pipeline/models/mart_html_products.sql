select * from {{ source('public','product_html') }}
qualify day=max(day) over(partition by code)
