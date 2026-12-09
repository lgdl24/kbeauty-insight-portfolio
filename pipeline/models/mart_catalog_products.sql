select day,brand,code,name,quantity,source_created,source_modified
from {{ source('public','catalog') }}
qualify day=max(day) over(partition by brand)
