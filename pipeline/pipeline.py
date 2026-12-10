"""Persist open-data observations by stable key, transform and publish only after dbt."""
import argparse
import json
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone, timedelta, date
from pathlib import Path
from zoneinfo import ZoneInfo

from sources import collect, now, BRANDS, FOCUS, STORES, TOPICS, TOPIC_PRODUCTS

HERE = Path(__file__).resolve().parent
SOURCES = ('wiki', 'catalog', 'prices', 'product_html', 'ownstore')
KEYS = {'wiki': ('topic','day'), 'catalog': ('brand','code','day'), 'prices': ('id',), 'product_html':('code','day'), 'ownstore':('store','product_no','day')}
FIELDS = {
    'wiki': {'topic':'varchar','day':'date','views':'bigint'},
    'catalog': {'day':'date','brand':'varchar','code':'varchar','name':'varchar','quantity':'varchar','source_created':'bigint','source_modified':'bigint'},
    'product_html': {'day':'date','code':'varchar','brand':'varchar','name':'varchar','title':'varchar','url':'varchar'},
    'ownstore': {'day':'date','store':'varchar','product_no':'varchar','kind':'varchar','name':'varchar','list_price_known':'boolean','price':'bigint','sale_price':'bigint','in_stock':'boolean','rating':'double','review_count':'bigint','url':'varchar'},
    'prices': {'id':'bigint','day':'date','code':'varchar','brand':'varchar','currency':'varchar','price':'double','regular':'double','discounted':'boolean'},
}


def atomic(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
        output.write(json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(',',':')).encode())
    os.replace(output.name, path)


def read(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def collect_to(state, source, run_id):
    current = datetime.now(timezone.utc)
    end = current.date() - timedelta(days=1)
    start = end - timedelta(days=89)
    day = current.astimezone(ZoneInfo('Asia/Seoul')).date().isoformat()
    result = dict(source=source, run_id=run_id, collected_at=now(), requested_start=start.isoformat(),
                  requested_end=end.isoformat(), snapshot_day=day, items=collect(source,start,end,day))
    # Only explicitly selected public factual columns are retained.
    encoded = json.dumps(result, ensure_ascii=False, sort_keys=True).encode()
    key = hashlib.sha256(encoded).hexdigest()
    atomic(state/'raw'/f'{key}.json', result)
    return dict(source=source, digest=key)


def merge(history, batches):
    history = {**history, 'ownstore': [{'store': 'anua', 'list_price_known': True, **row} for row in history.get('ownstore', [])]}
    # Only currently configured targets are published. A target removed from STORES or TOPICS leaves the release.
    configured = {s + ':' + no for s, c in STORES.items() for no in c['products']}
    history['ownstore'] = [r for r in history['ownstore'] if r['store'] + ':' + r['product_no'] in configured]
    history['wiki'] = [r for r in history.get('wiki', []) if r['topic'] in TOPICS]
    history['catalog'] = [r for r in history.get('catalog', []) if r['brand'] in BRANDS]
    for key in ('prices', 'product_html'):
        history[key] = [r for r in history.get(key, []) if r['code'] in FOCUS]
    for row in history['ownstore']:
        row['kind'] = STORES[row['store']]['kinds'][row['product_no']]
    def kept(key):
        source, _, item = key.partition('/')
        # Old ownstore ids without a store prefix are not configured, so they drop too.
        return item in {'ownstore': configured, 'wiki': TOPICS, 'catalog': BRANDS, 'prices': FOCUS, 'product_html': FOCUS}.get(source, ())
    history['operations'] = {k: v for k, v in history.get('operations', {}).items() if kept(k)}
    records = {key: {tuple(row[k] for k in KEYS[key]): row for row in history.get(key, [])} for key in SOURCES}
    operations = dict(history.get('operations', {}))
    for batch in batches:
        source = batch['source']
        for item in batch['items']:
            ident = source + '/' + item['item']
            operation = {k:v for k,v in item.items() if k != 'rows'}
            operation['observations'] = len(item['rows'])
            operation['last_success_at'] = operations.get(ident,{}).get('last_success_at')
            added = changed = 0
            if item['status'] in ('OK','NO_OBSERVATIONS'):
                operation['last_success_at'] = item['fetched_at']
                # The provider's current result is authoritative for the requested window.
                # Keep older days, clear records explicitly absent in a successful bounded response.
                old = records[source]
                incoming = {tuple(row[k] for k in KEYS[source]):row for row in item['rows']}
                if len(incoming) != len(item['rows']):
                    raise ValueError('duplicate source key')
                for key,row in incoming.items():
                    if key not in old: added += 1
                    elif old[key] != row: changed += 1
                if source == 'catalog':
                    remove = [k for k,r in old.items() if r['brand']==item['item'] and r['day']==batch['snapshot_day'] and k not in incoming]
                elif source == 'prices':
                    remove = [k for k,r in old.items() if r['code']==item['item'] and batch['requested_start']<=r['day']<=batch['requested_end'] and k not in incoming]
                else:
                    # API delays are possible. Keep previously observed dates if temporarily omitted.
                    remove = []
                for key in remove: del old[key]
                old.update(incoming)
            operation.update(added=added, changed=changed)
            operations[ident] = operation
    return {**{k:list(v.values()) for k,v in records.items()},'operations':operations}


def build(state, run_id, refs):
    history = read(state/'history.json', {})
    batches = []
    for ref in refs:
        path = state/'raw'/f"{ref['digest']}.json"
        batch = read(path, None)
        assert hashlib.sha256(json.dumps(batch, ensure_ascii=False, sort_keys=True).encode()).hexdigest() == ref['digest']
        assert batch['run_id'] == run_id and batch['source'] == ref['source']
        batches.append(batch)
    if set(b['source'] for b in batches) != set(SOURCES):
        raise ValueError('missing sources')
    data = merge(history,batches)
    if not any(v['status'] in ('OK','NO_OBSERVATIONS') for v in data['operations'].values()):
        atomic(state/'health.json', {'run_id':run_id,'checked_at':now(),'operations':data['operations'],'status':'ALL_FAILED'})
        return False
    import duckdb
    with tempfile.TemporaryDirectory(prefix='kbeauty-live-') as temp:
        work=Path(temp); warehouse=work/'live.duckdb'
        for name in ('models','sql_tests'):
            shutil.copytree(HERE/name,work/name)
        for name in ('dbt_project.yml','profiles.yml'):
            shutil.copy2(HERE/name,work/name)
        with duckdb.connect(str(warehouse)) as conn:
            conn.execute('create schema input')
            for key,fields in FIELDS.items():
                definition = ','.join(f'"{k}" {t}' for k,t in fields.items())
                conn.execute(f'create table input.{key} ({definition})')
                if data[key]:
                    placeholders = ','.join('?' for _ in fields)
                    conn.executemany(f'insert into input.{key} values ({placeholders})',
                                     [tuple(row[k] for k in fields) for row in data[key]])
        env={**os.environ,'LIVE_DUCKDB':str(warehouse),'DBT_SEND_ANONYMOUS_USAGE_STATS':'false'}
        command=[str(Path(sys.executable).parent/'dbt'),'build','--project-dir',str(work),'--profiles-dir',str(work)]
        result=subprocess.run(command,env=env,capture_output=True,text=True)
        (state/'dbt.log').write_text(result.stdout+result.stderr)
        result.check_returncode()
        checks=json.loads((work/'target/run_results.json').read_text())['results']
        out={'origin':'OPEN_PUBLIC_DATA','run_id':run_id,'published_at':now(),'focus':FOCUS,
             'stores':{k:{'label':c['label'],'role':c['role'],'base':c['base']} for k,c in STORES.items()},'topics':TOPICS,'topic_products':TOPIC_PRODUCTS,'operations':data['operations'],
             'checks':[{'id':r['unique_id'],'status':r['status']} for r in checks]}
        with duckdb.connect(str(warehouse),read_only=True) as conn:
            for table in ('ingredient_daily','catalog_daily','catalog_products','price_daily','html_products','ownstore_daily'):
                query=conn.execute('select * from live.output.mart_'+table+' order by all')
                out[table]=[dict(zip([d[0] for d in query.description],[v.isoformat() if isinstance(v,date) else v for v in row])) for row in query.fetchall()]
    # Keep last-good public release until a complete successful model build.
    atomic(state/'history.json',data)
    atomic(state/'release.json',out)
    atomic(state/'health.json',{'run_id':run_id,'checked_at':now(),'operations':data['operations'],
                                'status':'PARTIAL' if any(v['status']=='ERROR' for v in data['operations'].values()) else 'OK'})
    return True


def own_reviews_step(path):
    """Own-store reviews run after the market release. A failure here never changes that release."""
    try:
        from own_reviews import refresh
        run=refresh(path)
        print(json.dumps({'reviews':{'added':run['collect']['added'],'analysis':run['analysis']['status']}},ensure_ascii=False))
    except Exception as exc:
        atomic(path/'health.json',{'checked_at':now(),'status':'ERROR','error':(type(exc).__name__+' '+str(exc))[:200]})


def youtube_step(path):
    """YouTube comments through the Data API, only when YOUTUBE_API_KEY is set; otherwise recorded as waiting."""
    try:
        from youtube_comments import refresh
        run=refresh(path)
        print(json.dumps({'youtube':{'status':run['status'],'added':run.get('added',0)}},ensure_ascii=False))
    except Exception as exc:
        atomic(path/'health.json',{'checked_at':now(),'status':'ERROR','error':type(exc).__name__})


def briefing_step(state):
    """Weekly briefing cards from the published release and kept reviews. Decisions are never touched."""
    try:
        from briefing import generate
        from own_reviews import jsonl
        release=read(state/'release.json',None)
        if release is None:
            return
        yt=read(state/'youtube'/'summary.json',None)
        run=generate(state/'briefing',release,jsonl(state/'reviews'/'reviews.jsonl'),jsonl(state/'reviews'/'analysis.jsonl'),yt)
        print(json.dumps({'briefing':{k:run.get(k) for k in ('week','found','written','ai','blocked','template')}},ensure_ascii=False))
    except Exception as exc:
        atomic(state/'briefing'/'health.json',{'checked_at':now(),'status':'ERROR','error':(type(exc).__name__+' '+str(exc))[:200]})


def strategy_step(path):
    """Open market signals (Wikimedia, GDELT). Failures keep the last good rows and are marked FAILED."""
    try:
        from strategy_market import refresh
        print(json.dumps({'strategy':refresh(path)['status']}))
    except Exception as exc:
        print(json.dumps({'strategy':'ERROR','error':type(exc).__name__}))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('operation',choices=['collect','build','run'])
    parser.add_argument('state',type=Path)
    parser.add_argument('run_id')
    parser.add_argument('arg',nargs='?')
    args=parser.parse_args()
    if args.operation in ('collect', 'run') and os.environ.get('KBEAUTY_ENABLE_LIVE') != '1':
        parser.error('Live collection is disabled in this public edition. Review source terms and use KBEAUTY_ENABLE_LIVE=1 only with permission.')
    if args.operation=='collect':
        print(json.dumps(collect_to(args.state,args.arg,args.run_id)))
    else:
        if args.operation=='run':
            refs=[collect_to(args.state,s,args.run_id) for s in SOURCES]
        else:
            refs=json.loads(args.arg)
        try:
            published=build(args.state,args.run_id,refs)
        finally:
            if args.operation=='run':
                if os.environ.get('OWN_REVIEWS','on')!='off':
                    own_reviews_step(args.state/'reviews')
                # YouTube stays off until the API policy and derived-metric use are confirmed.
                if os.environ.get('KBEAUTY_YOUTUBE_APPROVED')=='1':
                    youtube_step(args.state/'youtube')
                briefing_step(args.state)
                strategy_step(args.state/'strategy-live.json')
        if not published:
            raise SystemExit(2)
        print(json.dumps({'status':'PUBLISHED','run':args.run_id}))


if __name__=='__main__':
    main()
