select p.topic, p.day, p.views,
       p.views-d.views as change_d1,
       p.views-w.views as change_d7,
       p.views-m.views as change_d30,
       case when w.views>0 then 100.0*(p.views-w.views)/w.views end as pct_d7
from {{ source('public','wiki') }} p
{% for a, days in [('d',1),('w',7),('m',30)] %}
left join {{ source('public','wiki') }} {{ a }}
on p.topic={{ a }}.topic and p.day-{{ days }}={{ a }}.day
{% endfor %}
