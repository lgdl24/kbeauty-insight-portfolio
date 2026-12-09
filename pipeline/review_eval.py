"""Compare review analysis providers on one fixed sample, then decide which one to adopt.

The adoption thresholds below were written before any model ran and are not tuned afterwards.
The reference for sentiment is the reviewer's own star rating together with their recommend
choice: both are entered by the person who wrote the review. Topics have no human reference yet,
so topic results are reported as agreement between providers, not as accuracy.

Inputs are the Sephora free sample kept outside git (state/datasets). The published output holds
aggregates only; per-review results, which quote review text, stay in state/review_eval.

    python pipeline/review_eval.py state/datasets/sephora-us-free pipeline/evidence/review_agent_eval.json
"""
import argparse
import hashlib
import json
import random
import re
from collections import Counter
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path

from review_agent import TOPICS, analyze, load_reviews

SKINCARE = ('CLINIQUE', 'Murad', 'point of view.', 'Sulwhasoo', 'Sunday Riley', 'Tatcha', 'The Ordinary', "Kiehl's Since 1851")
SOURCE = 'https://huggingface.co/datasets/happyendpoint/sephora-us-product-reviews'
EDITION_SHA = 'fe873d0fb472083dbd7b1fe2c71b3b186a4a005728ddd200342c1ac787a78038'
SEED, LOW, MID, HIGH, RERUN = 20261209, 35, 20, 35, 30

# Decided before the first run. A provider is adopted only if it passes all six.
THRESHOLDS = [
    dict(key='coverage', label='분석 완료율', op='>=', value=0.98, why='실패한 리뷰가 많으면 집계가 한쪽으로 쏠립니다.'),
    dict(key='grounding', label='근거 인용 일치율', op='>=', value=0.95, why='근거로 낸 문장이 원문에 그대로 있어야 사람이 확인할 수 있습니다.'),
    dict(key='polarity', label='평점 방향 균형 정확도', op='>=', value=0.85, why='낮은 평점과 높은 평점 리뷰를 각각 맞힌 비율의 평균입니다.'),
    dict(key='opposite', label='평점과 반대 방향 오류율', op='<=', value=0.03, why='1~2점 리뷰를 긍정으로, 4~5점 리뷰를 부정으로 읽는 실수는 보고서를 뒤집습니다.'),
    dict(key='stability', label='재실행 감성 일치율', op='>=', value=0.90, why='같은 리뷰를 다시 돌렸을 때 결과가 바뀌면 주간 비교가 흔들립니다.'),
    dict(key='cost_per_1k', label='1천 건당 비용(USD)', op='<=', value=2.0, why='월 1만 건 분석에 20달러 이내를 가정했습니다.'),
]
LABELS = {'rules': '규칙+VADER', 'claude-cli:haiku': 'Claude Haiku', 'claude-cli:sonnet': 'Claude Sonnet', 'claude-cli:opus': 'Claude Opus'}


def sample(reviews):
    rnd = random.Random(SEED)
    pick = lambda rows, n: rnd.sample(rows, min(n, len(rows)))
    low = pick([r for r in reviews if r['rating'] <= 2], LOW)
    mid = pick([r for r in reviews if r['rating'] == 3], MID)
    high = pick([r for r in reviews if r['rating'] >= 4], HIGH)
    out = low + mid + high
    rnd.shuffle(out)
    return out


def polar_side(r):
    """'low' or 'high' when the rating and the recommend choice point the same way, else None."""
    if r['rating'] <= 2 and r['recommended'] is False:
        return 'low'
    if r['rating'] >= 4 and r['recommended'] is True:
        return 'high'
    return None


def jaccard(a, b):
    return 1.0 if not a and not b else len(a & b) / len(a | b)


def topics_of(x):
    return {a['topic'] for a in x['aspects']}


def metrics(reviews, results, log, rerun=None):
    by = {x['id']: x for x in results}
    ok = [x for x in results if x['status'] == 'OK']
    sides = {r['id']: polar_side(r) for r in reviews}
    want = {'low': '부정', 'high': '긍정'}
    recall, outcome = {}, Counter()
    for side in ('low', 'high'):
        ids = [k for k, s in sides.items() if s == side]
        hits = 0
        for k in ids:
            got = by[k]['sentiment']
            if got == want[side]:
                hits += 1; outcome['correct'] += 1
            elif got is None:
                outcome['failed'] += 1
            elif got == '복합':
                outcome['mixed'] += 1
            elif got == '중립':
                outcome['neutral'] += 1
            else:
                outcome['opposite'] += 1
        recall[side] = hits / len(ids) if ids else None
    polar = sum(1 for s in sides.values() if s)
    proposed = sum(x['proposed'] for x in ok)
    dropped = sum(x['dropped'] for x in ok)
    mid = Counter(by[r['id']]['sentiment'] or '실패' for r in reviews if r['rating'] == 3)
    m = dict(
        n=len(reviews), ok=len(ok), failed=sum(x['status'] == 'FAILED' for x in results),
        skipped=sum(x['status'] == 'SKIPPED' for x in results),
        coverage=round(len(ok) / len(reviews), 4),
        first_try_problems=log.get('first_try_problems', 0), retries=log.get('retries', 0), calls=log.get('calls', 0),
        polar_n=polar, polarity=round((recall['low'] + recall['high']) / 2, 4),
        recall_low=round(recall['low'], 4), recall_high=round(recall['high'], 4),
        opposite=round(outcome['opposite'] / polar, 4), polar_outcomes=dict(outcome),
        three_star=dict(mid),
        aspects_proposed=proposed, aspects_dropped=dropped,
        grounding=round((proposed - dropped) / proposed, 4) if proposed else None,
        aspects_per_review=round(sum(len(x['aspects']) for x in ok) / len(ok), 2) if ok else None,
        topic_share={t: round(sum(t in topics_of(x) for x in ok) / len(ok), 3) for t in TOPICS} if ok else {},
        rating_conflicts=sum('rating_conflict' in x['flags'] for x in results),
        queue=sum(bool(x['flags']) for x in results),
        cost_usd=round(log.get('cost_usd', 0.0), 4),
        cost_per_1k=round(log.get('cost_usd', 0.0) / len(ok) * 1000, 3) if ok else None,
        seconds_per_review=round(log.get('call_seconds', 0.0) / len(reviews), 3),
        wall_seconds=log.get('wall_seconds'), models=log.get('models', []),
    )
    if rerun is not None:
        again, alog = rerun
        pairs = [(by[y['id']], y) for y in again if y['status'] == 'OK' and by[y['id']]['status'] == 'OK']
        m.update(stability=round(sum(a['sentiment'] == b['sentiment'] for a, b in pairs) / len(pairs), 4) if pairs else 0.0,
                 topic_stability=round(sum(jaccard(topics_of(a), topics_of(b)) for a, b in pairs) / len(pairs), 4) if pairs else 0.0,
                 rerun_n=len(again), rerun_cost_usd=round(alog.get('cost_usd', 0.0), 4))
        m['cost_usd'] = round(m['cost_usd'] + alog.get('cost_usd', 0.0), 4)
    else:
        m.update(stability=1.0, topic_stability=1.0, rerun_n=0, rerun_cost_usd=0.0)  # deterministic
    return m


def failure_types(reviews, results):
    """Counts only; the examples a person reads stay in the local detail file."""
    by = {x['id']: x for x in results}
    c = Counter()
    for r in reviews:
        x = by[r['id']]
        if x['status'] != 'OK':
            c['분석 실패' if x['status'] == 'FAILED' else '예산 초과로 건너뜀'] += 1; continue
        side = polar_side(r)
        if side and x['sentiment'] == {'low': '긍정', 'high': '부정'}[side]:
            c['평점과 반대 방향'] += 1
        elif side and x['sentiment'] == '중립':
            c['뚜렷한 평점인데 중립'] += 1
        elif side and x['sentiment'] == '복합':
            c['뚜렷한 평점인데 복합'] += 1
        if x['dropped']:
            c['원문에 없는 인용'] += x['dropped']
    return dict(c)


def passes(m):
    out = {}
    for t in THRESHOLDS:
        v = m.get(t['key'])
        out[t['key']] = v is not None and (v >= t['value'] if t['op'] == '>=' else v <= t['value'])
    return out


def decide(rows):
    """Cheapest provider that passes every threshold; None keeps the rules baseline plus a person."""
    passing = [r for r in rows if all(r['pass'].values()) and r['provider'] != 'rules']
    return min(passing, key=lambda r: (r['metrics']['cost_per_1k'], r['metrics']['seconds_per_review'])) if passing else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('dataset'); ap.add_argument('out')
    ap.add_argument('--providers', default='rules,claude-cli:haiku,claude-cli:sonnet,claude-cli:opus')
    ap.add_argument('--budget', type=float, default=3.0, help='USD cap across all providers')
    ap.add_argument('--state', default='state/review_eval')
    a = ap.parse_args()
    root = Path(a.dataset)
    digest = hashlib.sha256((root / 'reviews.csv').read_bytes()).hexdigest()
    if digest != EDITION_SHA:
        raise SystemExit('dataset is not the November 2026 edition this sample was fixed on')
    reviews = sample(load_reviews(root / 'reviews.csv', SKINCARE))
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    state = Path(a.state) / stamp
    state.mkdir(parents=True, exist_ok=True)
    rows, outputs, spent = [], {}, 0.0
    for provider in a.providers.split(','):
        left = a.budget - spent
        res, log = analyze(reviews, provider, budget_usd=left)
        rerun = None
        if provider != 'rules':
            rerun = analyze(reviews[:RERUN], provider, budget_usd=max(0.0, left - log['cost_usd']))
        m = metrics(reviews, res, log, rerun)
        spent += m['cost_usd']
        outputs[provider] = res
        with (state / (provider.replace(':', '_') + '.jsonl')).open('w') as f:
            for r, x in zip(reviews, res):
                f.write(json.dumps({**x, 'rating': r['rating'], 'recommended': r['recommended'], 'text': r['text']}, ensure_ascii=False) + '\n')
        rows.append(dict(provider=provider, label=LABELS.get(provider, provider), metrics=m, pass_=None,
                         failures=failure_types(reviews, res), errors=log.get('errors', [])[:5]))
        rows[-1]['pass'] = passes(m); rows[-1].pop('pass_')
        print(provider, {k: m[k] for k in ('coverage', 'grounding', 'polarity', 'opposite', 'stability', 'cost_per_1k', 'seconds_per_review')}, flush=True)
    agreement = []
    for p, q in combinations(outputs, 2):
        pairs = [(x, y) for x, y in zip(outputs[p], outputs[q]) if x['status'] == y['status'] == 'OK']
        agreement.append(dict(a=p, b=q, n=len(pairs),
                              sentiment_same=round(sum(x['sentiment'] == y['sentiment'] for x, y in pairs) / len(pairs), 4) if pairs else None,
                              topic_jaccard=round(sum(jaccard(topics_of(x), topics_of(y)) for x, y in pairs) / len(pairs), 4) if pairs else None))
    chosen = decide(rows)
    rated = Counter('1~2점' if r['rating'] <= 2 else '3점' if r['rating'] == 3 else '4~5점' for r in reviews)
    result = dict(
        generated_at=datetime.now(timezone.utc).isoformat(timespec='seconds'),
        origin='LICENSED_HISTORICAL_SAMPLE',
        dataset=dict(source=SOURCE, provider='Happy Endpoint / Sephora US', edition='November 2026', sha256=digest,
                     terms='자체 분석과 집계·시각화 공개 허용, 개별 리뷰 원문 재배포 금지. 이 파일에는 원문이 없습니다.'),
        sample=dict(n=len(reviews), seed=SEED, by_rating=dict(rated), polar=sum(1 for r in reviews if polar_side(r)),
                    products=len({r['product'] for r in reviews}), locales=dict(Counter(r['locale'] for r in reviews)),
                    rerun=RERUN, brands=list(SKINCARE)),
        reference='감성 기준은 리뷰 작성자 본인이 매긴 별점과 추천 여부입니다. 1~2점이면서 추천하지 않음은 부정, 4~5점이면서 추천함은 긍정으로 보고, 3점과 둘이 엇갈리는 리뷰는 정확도에서 뺐습니다. 주제는 사람 정답이 아직 없어 정확도가 아니라 제공자 사이 일치도로만 봅니다.',
        thresholds=THRESHOLDS, providers=rows, agreement=agreement,
        adopted=chosen['provider'] if chosen else None,
        decision=('%s: 여섯 기준을 모두 통과한 제공자 중 1천 건당 비용이 가장 낮습니다.' % chosen['label']) if chosen else
                 '여섯 기준을 모두 통과한 모델이 없어 규칙 기반 결과와 사람 검토를 유지합니다.',
        budget_usd=a.budget, spent_usd=round(spent, 4), detail_dir=str(state),
    )
    Path(a.out).write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print('adopted', result['adopted'], 'spent', result['spent_usd'])


if __name__ == '__main__':
    main()
