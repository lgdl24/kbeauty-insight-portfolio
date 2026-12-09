"""Run the adopted review agent over the Sephora skincare sample and publish counts only.

    python pipeline/review_insights.py state/datasets/sephora-us-free pipeline/evidence/review_insights.json

The provider defaults to the one review_eval.py adopted. Per-review results and the list a person
should check (with review text) are written to state/review_agent/, which git ignores.
"""
import argparse
import csv
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from review_agent import TOPICS, analyze, load_reviews
from review_eval import SKINCARE, SOURCE, EDITION_SHA
import hashlib

FLAG_KO = {'rating_conflict': '별점과 반대 감성', 'ungrounded_quote': '원문에 없는 인용', 'failed': '분석 실패'}


def topic_table(results):
    t = {k: Counter() for k in TOPICS}
    for x in results:
        for a in x['aspects']:
            t[a['topic']][a['tone']] += 1
    return [dict(topic=k, label=TOPICS[k], positive=c['긍정'], negative=c['부정'], neutral=c['중립'],
                 mentions=sum(c.values())) for k, c in t.items() if sum(c.values())]


def summary(reviews, results):
    ok = [x for x in results if x['status'] == 'OK']
    return dict(n=len(reviews), ok=len(ok), failed=len(results) - len(ok),
                sentiments=dict(Counter(x['sentiment'] for x in ok)),
                stars=dict(Counter('1~2점' if r['rating'] <= 2 else '3점' if r['rating'] == 3 else '4~5점' for r in reviews)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('dataset'); ap.add_argument('out')
    ap.add_argument('--provider')
    ap.add_argument('--eval', default='pipeline/evidence/review_agent_eval.json')
    ap.add_argument('--budget', type=float, default=1.0)
    ap.add_argument('--state', default='state/review_agent')
    a = ap.parse_args()
    root = Path(a.dataset)
    digest = hashlib.sha256((root / 'reviews.csv').read_bytes()).hexdigest()
    if digest != EDITION_SHA:
        raise SystemExit('dataset is not the November 2026 edition')
    evaluation = json.loads(Path(a.eval).read_text())
    provider = a.provider or evaluation['adopted']
    if not provider:
        raise SystemExit('no provider passed the adoption thresholds; pass --provider rules to run the baseline')
    with open(root / 'products.csv', encoding='utf-8-sig', newline='') as f:
        products = {r['productId']: r for r in csv.DictReader(f) if r['brandName'] in SKINCARE}
    reviews = load_reviews(root / 'reviews.csv', SKINCARE)
    results, log = analyze(reviews, provider, budget_usd=a.budget)
    by = {x['id']: x for x in results}
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    state = Path(a.state)
    state.mkdir(parents=True, exist_ok=True)
    with (state / ('%s.jsonl' % stamp)).open('w') as f:
        for r in reviews:
            f.write(json.dumps({**by[r['id']], 'rating': r['rating'], 'product': r['product'], 'text': r['text']}, ensure_ascii=False) + '\n')
    queue = [(r, by[r['id']]) for r in reviews if by[r['id']]['flags']]
    with (state / 'queue.csv').open('w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['review_id', 'brand', 'rating', 'model_sentiment', 'reason', 'decision', 'note', 'text'])
        for r, x in queue:
            w.writerow([r['id'], r['brand'], r['rating'], x['sentiment'] or '', ', '.join(FLAG_KO[k] for k in x['flags']), '', '', r['text']])
    groups = []
    for pid, p in products.items():
        rv = [r for r in reviews if r['product'] == pid]
        res = [by[r['id']] for r in rv]
        split = {}
        for key, pick in (('incentivized', True), ('not_incentivized', False)):
            part = [r for r in rv if r['incentivized'] is pick]
            split[key] = summary(part, [by[r['id']] for r in part])
        groups.append(dict(product=pid, brand=p['brandName'], name=p['displayName'], **summary(rv, res),
                           incentive=split, incentive_unknown=sum(r['incentivized'] is None for r in rv),
                           topics=topic_table(res), review=sum(bool(x['flags']) for x in res)))
    days = sorted(r['day'] for r in reviews if r['day'])
    ok = [x for x in results if x['status'] == 'OK']
    out = dict(
        generated_at=datetime.now(timezone.utc).isoformat(timespec='seconds'), origin='LICENSED_HISTORICAL_SAMPLE',
        dataset=dict(source=SOURCE, provider='Happy Endpoint / Sephora US', edition='November 2026', sha256=digest,
                     dates=[days[0], days[-1]], terms='집계만 공개합니다. 리뷰 원문과 인용은 이 파일에 없습니다.'),
        provider=provider, models=log['models'], n=len(reviews), ok=len(ok),
        failed=sum(x['status'] == 'FAILED' for x in results), skipped=sum(x['status'] == 'SKIPPED' for x in results),
        aspects_proposed=sum(x['proposed'] for x in ok), aspects_dropped=sum(x['dropped'] for x in ok),
        review_queue=dict(n=len(queue), reasons=dict(Counter(FLAG_KO[k] for _, x in queue for k in x['flags']))),
        cost_usd=log['cost_usd'], wall_seconds=log['wall_seconds'],
        sentiments=dict(Counter(x['sentiment'] for x in ok)), topics=topic_table(ok), groups=groups,
    )
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n')
    print({k: out[k] for k in ('provider', 'n', 'ok', 'failed', 'aspects_proposed', 'aspects_dropped', 'review_queue', 'cost_usd', 'wall_seconds')})


if __name__ == '__main__':
    main()
