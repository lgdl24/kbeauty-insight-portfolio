"""Sungboon Editor official store reviews (sungboon.com; Milk Touch until 2026-12-10): keep new reviews each refresh, analyse them with the adopted
agent, publish counts only.

What sungboon.com allows (robots.txt and terms of use, checked 2026-12-10; milktouch.co.kr had the same rules):
- Allowed: the first page of the review board, the first page of each product's review list, and
  single review pages. Further list pages (`page=`) and category filters are disallowed, so a
  product with more than 15 reviews is covered from its newest 15 on, and history grows with each
  refresh instead of being back-filled.
- The terms have no clause against reading public pages. Reviews are their writers' works: the text
  stays in local state (not in git, not on the site) and only counts are published. The writer's
  masked name, IP field and attached photos are not read into storage.

Usage: python own_reviews.py run <state_dir> [--provider P] [--budget USD] [--max-new N]
REVIEW_PROVIDER=off skips analysis; reviews are still kept and shown as waiting.
"""
import argparse
import csv
import html
import json
import os
import re
import shutil
import tempfile
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import review_agent
from sources import OWN_STORE, STORES, now, page

HERE = Path(__file__).resolve().parent
STORE = STORES[OWN_STORE]
BOARD = STORE['base'] + '/board/review/4/'
PRODUCT_LIST = STORE['base'] + '/board/product/list.html?board_no=4&link_product_no={}'
ARTICLE = STORE['base'] + '/article/review/4/{}/'
NAVERPAY = re.compile(r'\(\s*(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\s*에 등록된 네이버 페이 구매평\s*\)')
QUEUE_REASONS = {'rating_conflict': '별점과 반대 감성', 'ungrounded_quote': '원문에 없는 인용', 'failed': '분석 실패'}


def clean(fragment):
    text = re.sub(r'<br\s*/?>|</p>|</div>', '\n', fragment, flags=re.I)
    text = html.unescape(re.sub(r'<[^>]+>', '', text)).replace('\xa0', ' ')
    text = re.sub(r'[ \t]+', ' ', text)
    return re.sub(r'\s*\n\s*', '\n', text).strip()


def parse_list(text):
    """Rows of one review list page: id, list number, product, posting day and the writer's star rating."""
    body = re.search(r'<tbody class="xans-element- xans-board xans-board-list-4[^"]*"[^>]*>(.*?)</tbody>', text, re.S)
    if body is None:
        if 'xans-board-listpackage-4' in text and 'xans-board-empty-4' in text:
            return []
        raise ValueError('review list markup changed')
    rows = []
    for tr in re.findall(r'<tr[^>]*>(.*?)</tr>', body.group(1), re.S):
        aid = re.search(r'href="/article/[^"/]+/4/(\d+)/"', tr)
        product = re.search(r'href="/product/[^"]*/(\d+)/"[^>]*>.*?<span>(.*?)</span>', tr, re.S)
        if not aid or not product:
            continue  # notices have no product
        number = re.search(r'<td>\s*(\d+)\s*</td>', tr)
        day = re.search(r'class="txtNum">(\d{4}-\d{2}-\d{2})<', tr)
        rating = re.search(r'alt="([1-5])점"', tr)
        rows.append(dict(id=aid.group(1), number=int(number.group(1)) if number else None, product_no=product.group(1),
                         product_name=clean(product.group(2))[:200], day=day.group(1) if day else None,
                         rating=int(rating.group(1)) if rating else None))
    return rows


def parse_article(text, aid):
    """Body of one review page. Photos, the writer and the IP field are left out."""
    if '/4/%s/' % aid not in text and 'no=%s&' % aid not in text:
        raise ValueError('review page does not match the requested review')
    part = re.search(r'<div class="detail">(.*?)</td>', text, re.S)
    if part is None:
        raise ValueError('review markup changed')
    body = re.sub(r'<img[^>]*>', '', part.group(1))
    paid = NAVERPAY.search(clean(body))
    body = NAVERPAY.sub('', clean(body)).strip()
    return dict(text=body[:5000], channel='naverpay' if paid else 'store')


def jsonl(path):
    if not path.exists():
        return {}
    return {r['id']: r for r in map(json.loads, path.read_text().splitlines()) if r}


def write_jsonl(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False, encoding='utf-8') as out:
        for r in sorted(records.values(), key=lambda r: (0, int(r['id']), '') if str(r['id']).isdigit() else (1, 0, str(r['id']))):
            out.write(json.dumps(r, ensure_ascii=False) + '\n')
    os.replace(out.name, path)


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False, encoding='utf-8') as out:
        out.write(json.dumps(data, ensure_ascii=False, indent=1))
    os.replace(out.name, path)


def collect(state, fetch=page, products=None, max_new=150):
    """Read the allowed list pages, then each review not seen before. Returns what happened."""
    products = list(products if products is not None else STORE['products'])
    reviews = jsonl(state / 'reviews.jsonl')
    ops, seen, lists = {}, {}, {}
    for key, url in [('board', BOARD)] + [('product:' + no, PRODUCT_LIST.format(no)) for no in products]:
        try:
            rows = parse_list(fetch(url))
        except Exception as exc:
            ops[key] = dict(status='ERROR', error=type(exc).__name__, at=now())
            continue
        ops[key] = dict(status='OK', rows=len(rows), at=now())
        for r in rows:
            seen.setdefault(r['id'], r)
        if key != 'board':
            # The list number counts down from the product's total on the board. sungboon.com's list has no
            # number column, so there the total is unknown and nothing is removed for being unlisted.
            numbers = [r['number'] for r in rows if r['number'] is not None]
            lists[key.split(':')[1]] = dict(total=max(numbers) if numbers else (0 if not rows else None), visible=len(rows))
    new = sorted((r for r in seen.values() if r['id'] not in reviews), key=lambda r: int(r['id']))
    added = failed = 0
    for r in new[:max_new]:
        try:
            body = parse_article(fetch(ARTICLE.format(r['id'])), r['id'])
        except Exception as exc:
            failed += 1
            ops['review:' + r['id']] = dict(status='ERROR', error=type(exc).__name__, at=now())
            continue
        reviews[r['id']] = dict(id=r['id'], product_no=r['product_no'], product_name=r['product_name'], day=r['day'],
                                rating=r['rating'], channel=body['channel'], text=body['text'], first_seen=now())
        added += 1
    # A writer can delete a review. Where a product's whole list fits on the first page, a kept review
    # that is no longer listed is removed with its text and analysis.
    removed = []
    for no, info in lists.items():
        if ops['product:' + no]['status'] == 'OK' and info['total'] is not None and info['visible'] >= info['total']:
            listed = {i for i, r in seen.items() if r['product_no'] == no}
            removed += [i for i, r in reviews.items() if r['product_no'] == no and i not in listed]
    for i in removed:
        reviews.pop(i)
    write_jsonl(state / 'reviews.jsonl', reviews)
    board = json.loads((state / 'board.json').read_text()) if (state / 'board.json').exists() else {}
    for no, info in lists.items():
        board[no] = dict(info, checked_at=now())
    write_json(state / 'board.json', board)
    return dict(at=now(), lists=sum(1 for k in ops if not k.startswith('review:')),
                list_errors=sum(1 for k, v in ops.items() if not k.startswith('review:') and v['status'] == 'ERROR'),
                added=added, failed=failed, waiting=max(0, len(new) - max_new), removed=removed, ops=ops)


def default_provider():
    chosen = os.environ.get('REVIEW_PROVIDER')
    if chosen:
        return chosen
    evaluation = HERE / 'evidence' / 'review_agent_eval.json'
    if not evaluation.exists():
        return 'off'
    return json.loads(evaluation.read_text()).get('adopted') or 'off'


def provider_ready(provider):
    """The local Claude Code CLI must be installed for a claude-cli provider."""
    return not provider.startswith('claude-cli:') or bool(shutil.which(review_agent.CLAUDE))


def analyse(state, provider=None, budget=0.3, call=None):
    """Analyse kept reviews that have no successful result yet. Never re-analyses an OK result."""
    provider = provider or default_provider()
    reviews, results = jsonl(state / 'reviews.jsonl'), jsonl(state / 'analysis.jsonl')
    for gone in set(results) - set(reviews):
        results.pop(gone)
    todo = [r for r in reviews.values() if r['text'].strip() and results.get(r['id'], {}).get('status') != 'OK']
    info = dict(at=now(), provider=provider, todo=len(todo), analysed=0, failed=0, skipped=0, cost_usd=0.0, models=[])
    if todo and provider == 'off':
        info['status'] = 'OFF'
    elif todo and call is None and not provider_ready(provider):
        info['status'] = 'NO_PROVIDER'
    elif todo:
        out, log = review_agent.analyze([dict(id=r['id'], text=r['text'], rating=r['rating']) for r in todo], provider,
                                        budget_usd=budget, call=call)
        for x in out:
            results[x['id']] = dict(x, analysed_at=info['at'])
        counts = Counter(x['status'] for x in out)
        info.update(status='OK', analysed=counts['OK'], failed=counts['FAILED'], skipped=counts['SKIPPED'],
                    cost_usd=log['cost_usd'], models=log.get('models', []), seconds=log.get('wall_seconds'))
    else:
        info['status'] = 'UP_TO_DATE'
    write_jsonl(state / 'analysis.jsonl', results)
    return info


def summarize(state, today=None):
    """Counts for the site. No review text, quote or writer leaves this function."""
    today = today or datetime.now(ZoneInfo('Asia/Seoul')).date()
    reviews, results = jsonl(state / 'reviews.jsonl'), jsonl(state / 'analysis.jsonl')
    board = json.loads((state / 'board.json').read_text()) if (state / 'board.json').exists() else {}
    runs = [json.loads(x) for x in (state / 'runs.jsonl').read_text().splitlines()] if (state / 'runs.jsonl').exists() else []
    ok = {i: x for i, x in results.items() if x['status'] == 'OK' and i in reviews}
    queue = [(r, results.get(i)) for i, r in reviews.items() if r['text'].strip() and results.get(i) and (results[i]['flags'])]

    def days_of(items):
        return [r['day'] for r in items if r['day']]

    def topics(ids):
        c = {k: Counter() for k in review_agent.TOPICS}
        for i in ids:
            for a in ok[i]['aspects']:
                c[a['topic']][a['tone']] += 1
        return [dict(topic=k, label=review_agent.TOPICS[k], positive=v['긍정'], negative=v['부정'], neutral=v['중립'],
                     mentions=sum(v.values())) for k, v in c.items() if sum(v.values())]

    def group(no, items):
        ids = [r['id'] for r in items]
        rated = [r['rating'] for r in items if r['rating']]
        return dict(product_no=no, name=STORE['products'].get(no) or items[0]['product_name'], monitored=no in STORE['products'],
                    kind=STORE['kinds'].get(no), kept=len(items), board_total=board.get(no, {}).get('total'),
                    stars=dict(Counter(str(x) for x in rated)), star_mean=round(sum(rated) / len(rated), 2) if rated else None,
                    analysed=sum(i in ok for i in ids), sentiments=dict(Counter(ok[i]['sentiment'] for i in ids if i in ok)),
                    topics=topics([i for i in ids if i in ok]), queue=sum(1 for r, _ in queue if r['product_no'] == no),
                    first_day=min(days_of(items), default=None), last_day=max(days_of(items), default=None))

    by_product = {}
    for r in reviews.values():
        by_product.setdefault(r['product_no'], []).append(r)
    groups = [group(no, items) for no, items in by_product.items()]
    groups.sort(key=lambda g: (not g['monitored'], -g['kept']))
    for no in STORE['products']:
        if no not in by_product:
            groups.append(dict(product_no=no, name=STORE['products'][no], monitored=True, kind=STORE['kinds'].get(no), kept=0,
                               board_total=board.get(no, {}).get('total'), analysed=0, sentiments={}, topics=[], queue=0))
    week = (today - timedelta(days=6)).isoformat()
    days = Counter(r['day'] for r in reviews.values() if (r['day'] or '') >= (today - timedelta(days=29)).isoformat())
    # Check on Korean reviews: does the reading agree with the writer's own stars?
    low = [i for i in ok if reviews[i]['rating'] and reviews[i]['rating'] <= 2]
    high = [i for i in ok if reviews[i]['rating'] and reviews[i]['rating'] >= 4]
    reasons = Counter(QUEUE_REASONS.get(f, f) for _, x in queue for f in x['flags'])
    monitored = [g for g in groups if g['monitored']]
    return dict(
        origin='OWN_STORE_REVIEWS', generated_at=now(), source=BOARD, store='성분에디터 한국 공식몰 리뷰 게시판',
        kept=len(reviews), with_text=sum(1 for r in reviews.values() if r['text'].strip()), analysed=len(ok),
        waiting=sum(1 for i, r in reviews.items() if r['text'].strip() and i not in ok),
        channels=dict(Counter(r['channel'] for r in reviews.values())),
        first_day=min(days_of(reviews.values()), default=None), last_day=max(days_of(reviews.values()), default=None),
        last_7_days=sum(1 for r in reviews.values() if (r['day'] or '') >= week),
        daily=[dict(day=d, n=days[d]) for d in sorted(days)],
        monitored_kept=sum(g['kept'] for g in monitored),
        monitored_board_total=sum(g['board_total'] or 0 for g in monitored) if all(g.get('board_total') is not None for g in monitored) else None,
        sentiments=dict(Counter(x['sentiment'] for x in ok.values())),
        topics=topics(list(ok)), groups=groups,
        review_queue=dict(n=len(queue), reasons=dict(reasons)),
        aspects_proposed=sum(x['proposed'] for x in ok.values()), aspects_dropped=sum(x['dropped'] for x in ok.values()),
        korean_check=dict(low=len(low), low_not_positive=sum(ok[i]['sentiment'] != '긍정' for i in low),
                          high=len(high), high_not_negative=sum(ok[i]['sentiment'] != '부정' for i in high)),
        providers=sorted({x['provider'] for x in ok.values()}),
        cost_usd=round(sum(r.get('analysis', {}).get('cost_usd', 0) for r in runs), 6),
        runs=[dict(at=r['at'], added=r['collect']['added'], removed=len(r['collect']['removed']), list_errors=r['collect']['list_errors'],
                   analysed=r.get('analysis', {}).get('analysed', 0), analysis=r.get('analysis', {}).get('status'),
                   cost_usd=r.get('analysis', {}).get('cost_usd', 0)) for r in runs[-30:]],
    )


def write_queue(state):
    """Reviews a person should read, with their text, for the local review queue only."""
    reviews, results = jsonl(state / 'reviews.jsonl'), jsonl(state / 'analysis.jsonl')
    with (state / 'queue.csv').open('w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['review_id', 'product', 'day', 'rating', 'model_sentiment', 'reason', 'decision', 'note', 'text'])
        for i, x in sorted(results.items(), key=lambda kv: int(kv[0])):
            if x['flags'] and i in reviews:
                r = reviews[i]
                w.writerow([i, r['product_name'], r['day'], r['rating'], x['sentiment'] or '',
                            ', '.join(QUEUE_REASONS.get(f, f) for f in x['flags']), '', '', r['text']])


def refresh(state, provider=None, budget=None, max_new=150, fetch=page, call=None):
    state = Path(state)
    state.mkdir(parents=True, exist_ok=True)
    budget = float(os.environ.get('REVIEW_BUDGET_USD', 0.3)) if budget is None else budget
    run = dict(at=now(), collect=collect(state, fetch=fetch, max_new=max_new))
    run['analysis'] = analyse(state, provider, budget, call=call)
    with (state / 'runs.jsonl').open('a', encoding='utf-8') as f:
        f.write(json.dumps({**run, 'collect': {k: v for k, v in run['collect'].items() if k != 'ops'}}, ensure_ascii=False) + '\n')
    write_json(state / 'summary.json', summarize(state))
    write_queue(state)
    return run


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('operation', choices=['run', 'summary'])
    ap.add_argument('state', type=Path)
    ap.add_argument('--provider')
    ap.add_argument('--budget', type=float)
    ap.add_argument('--max-new', type=int, default=150)
    a = ap.parse_args()
    if os.environ.get('KBEAUTY_ENABLE_LIVE') != '1':
        ap.error('Live review collection requires an authorized source and KBEAUTY_ENABLE_LIVE=1.')
    if a.operation == 'summary':
        write_json(a.state / 'summary.json', summarize(a.state))
        return
    run = refresh(a.state, a.provider, a.budget, a.max_new)
    c, s = run['collect'], run['analysis']
    print(json.dumps(dict(added=c['added'], removed=len(c['removed']), list_errors=c['list_errors'], failed=c['failed'],
                          analysis=s['status'], analysed=s['analysed'], cost_usd=s['cost_usd']), ensure_ascii=False))


if __name__ == '__main__':
    main()
