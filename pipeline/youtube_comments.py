"""YouTube comments on Milk Touch videos, through the YouTube Data API only (scraping YouTube is
not allowed by its developer policies).

Policy limits built in (YouTube API Services Developer Policies III.E.4, checked 2026-12-09):
- Public comments are data obtained without the commenter's authorisation: kept only as long as
  needed and never more than 30 days. Only comments written in the last 30 days are read, every
  run first deletes comments fetched more than 30 days ago with their analysis, and a weekly full
  pass drops comments YouTube no longer returns.
- Only the comment text, its id, video, times and like count are kept. The commenter's name,
  channel and picture are not stored, and nothing is inferred about the commenter.
- Sentiment is a metric this tool computes, not a YouTube figure. Keeping it past 30 days needs
  the derived-metrics amendment accepted through YouTube's audit form; until then summaries cover
  the 30-day window only.

The agent proposes candidate videos once a week (search costs 100 quota units); only videos a
person approves are followed. The key comes from YOUTUBE_API_KEY and is never logged.

Usage: python youtube_comments.py run <state_dir>
"""
import argparse
import csv
import html
import json
import os
import re
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import review_agent
from own_reviews import QUEUE_REASONS, default_provider, jsonl, provider_ready, write_json, write_jsonl
from sources import UA, now

API = 'https://www.googleapis.com/youtube/v3/'
KEEP_DAYS = 30
SEARCH_EVERY_DAYS = 7
QUERIES = ('성분에디터', 'sungboon editor', '成分エディター')
MAX_PAGES = 5


class YouTubeError(Exception):
    def __init__(self, status, reason):
        super().__init__('%s %s' % (status, reason))
        self.status, self.reason = status, reason


def http(url):
    """GET one API URL. Errors carry YouTube's reason, never the URL (it holds the key)."""
    time.sleep(0.5)
    try:
        with urlopen(Request(url, headers={'User-Agent': UA, 'Accept': 'application/json'}), timeout=30) as r:
            return json.loads(r.read(4 * 1024 * 1024))
    except HTTPError as e:
        try:
            reason = json.loads(e.read())['error']['errors'][0]['reason']
        except Exception:
            reason = 'http_error'
        raise YouTubeError(e.code, reason) from None


def call(path, params, key, fetch=http):
    return fetch(API + path + '?' + urlencode({**params, 'key': key}))


SECRETS = Path(os.environ.get('KBEAUTY_SECRETS') or Path.home() / '.config' / 'kbeauty-insight' / 'secrets.env')


def secret(name):
    """Environment first, then the private file outside the repository (KEY=value lines). Never printed."""
    if os.environ.get(name):
        return os.environ[name]
    try:
        for line in SECRETS.read_text().splitlines():
            m = re.match(r"\s*(?:export\s+)?%s\s*=\s*['\"]?([^'\"\s#]*)" % re.escape(name), line)
            if m and m.group(1):
                return m.group(1)
    except OSError:
        pass
    return ''


def ago(stamp, days):
    return datetime.fromisoformat(stamp) < datetime.now(timezone.utc) - timedelta(days=days)


def videos(state):
    path = state / 'videos.json'
    return json.loads(path.read_text()) if path.exists() else {}


def candidates(state):
    path = state / 'candidates.csv'
    if not path.exists():
        return []
    with path.open(encoding='utf-8') as f:
        return list(csv.DictReader(f))


def decide_video(state, video_id, decision, note=''):
    """A person approves or drops a candidate. Only approved videos are followed."""
    if not re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id) or decision not in ('follow', 'drop'):
        raise ValueError('bad video decision')
    found = {r['video_id']: r for r in candidates(state)}
    if video_id not in found:
        raise ValueError('not a proposed candidate')
    chosen = videos(state)
    chosen[video_id] = dict(status=decision, title=found[video_id]['title'][:200], query=found[video_id]['query'],
                            decided_at=now(), note=str(note)[:500])
    write_json(state / 'videos.json', chosen)
    return chosen[video_id]


def propose(state, key, fetch=http):
    """Weekly candidate search. Search order is YouTube relevance, not popularity or sales."""
    seen = {}
    for q in QUERIES:
        data = call('search', dict(part='snippet', type='video', q=q, maxResults=15, order='relevance'), key, fetch)
        for item in data.get('items', []):
            vid = item.get('id', {}).get('videoId')
            if vid and vid not in seen:
                s = item['snippet']
                seen[vid] = dict(video_id=vid, title=html.unescape(s.get('title', ''))[:200], channel=html.unescape(s.get('channelTitle', ''))[:100],
                                 published=s.get('publishedAt', '')[:10], query=q, url='https://www.youtube.com/watch?v=' + vid)
    chosen = videos(state)
    with (state / 'candidates.csv').open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, ['video_id', 'title', 'channel', 'published', 'query', 'url'])
        w.writeheader()
        for row in seen.values():
            if row['video_id'] not in chosen:
                w.writerow(row)
    write_json(state / 'search.json', dict(at=now(), queries=list(QUERIES), found=len(seen)))
    return len(seen)


def fetch_comments(state, key, fetch=http, full=False):
    """Top-level comments of followed videos written in the last 30 days, newest first.

    A normal run stops at the first comment already kept. A full run (weekly) reads the whole
    30-day window again and drops kept comments YouTube no longer returns (deleted or hidden),
    so the local copy stays consistent with YouTube.
    """
    kept = jsonl(state / 'comments.jsonl')
    since = (datetime.now(timezone.utc) - timedelta(days=KEEP_DAYS)).isoformat()
    ops, added, gone = {}, 0, 0
    for vid, v in videos(state).items():
        if v['status'] != 'follow':
            continue
        token, pages, stop, returned = None, 0, False, set()
        try:
            while not stop and pages < MAX_PAGES:
                params = dict(part='snippet', videoId=vid, maxResults=100, order='time', textFormat='plainText')
                if token:
                    params['pageToken'] = token
                data = call('commentThreads', params, key, fetch)
                pages += 1
                for item in data.get('items', []):
                    c = item['snippet']['topLevelComment']
                    s = c['snippet']
                    if (s.get('publishedAt') or '') < since[:19]:
                        stop = True
                        break
                    returned.add(c['id'])
                    if c['id'] in kept:
                        if not full:
                            stop = True
                            break
                        continue
                    kept[c['id']] = dict(id=c['id'], video_id=vid, text=s.get('textDisplay', '')[:5000],
                                         published=s.get('publishedAt'), updated=s.get('updatedAt'),
                                         likes=s.get('likeCount', 0), fetched_at=now())
                    added += 1
                token = data.get('nextPageToken')
                stop = stop or not token
            complete = stop or not token
            if full and complete:
                for i in [i for i, c in kept.items() if c['video_id'] == vid and i not in returned]:
                    kept.pop(i)
                    gone += 1
            ops[vid] = dict(status='OK', pages=pages, complete=complete)
        except YouTubeError as e:
            ops[vid] = dict(status='COMMENTS_DISABLED' if e.reason == 'commentsDisabled' else 'ERROR', error=e.reason)
            if e.reason in ('quotaExceeded', 'keyInvalid', 'forbidden', 'accessNotConfigured'):
                break
    write_jsonl(state / 'comments.jsonl', kept)
    return dict(added=added, gone=gone, ops=ops)


def purge(state):
    """Delete comments fetched more than 30 days ago, and their analysis."""
    kept, results = jsonl(state / 'comments.jsonl'), jsonl(state / 'analysis.jsonl')
    old = [i for i, c in kept.items() if ago(c['fetched_at'], KEEP_DAYS)]
    for i in old:
        kept.pop(i)
    for i in set(results) - set(kept):
        results.pop(i)
    write_jsonl(state / 'comments.jsonl', kept)
    write_jsonl(state / 'analysis.jsonl', results)
    return len(old)


def summarize(state, status, info=None):
    kept, results = jsonl(state / 'comments.jsonl'), jsonl(state / 'analysis.jsonl')
    ok = {i: x for i, x in results.items() if x['status'] == 'OK' and i in kept}
    chosen = videos(state)
    proposed = candidates(state)

    def topics(ids):
        c = {k: Counter() for k in review_agent.TOPICS}
        for i in ids:
            for a in ok[i]['aspects']:
                c[a['topic']][a['tone']] += 1
        return [dict(topic=k, label=review_agent.TOPICS[k], positive=v['긍정'], negative=v['부정'], neutral=v['중립'],
                     mentions=sum(v.values())) for k, v in c.items() if sum(v.values())]

    per_video = []
    for vid, v in chosen.items():
        if v['status'] != 'follow':
            continue
        ids = [i for i, c in kept.items() if c['video_id'] == vid]
        per_video.append(dict(video_id=vid, title=v['title'], comments=len(ids), analysed=sum(i in ok for i in ids),
                              sentiments=dict(Counter(ok[i]['sentiment'] for i in ids if i in ok)),
                              topics=topics([i for i in ids if i in ok])))
    return dict(origin='YOUTUBE_COMMENTS', generated_at=now(), status=status, keep_days=KEEP_DAYS,
                note='감성과 주제는 이 도구가 계산한 값이며 YouTube가 낸 수치가 아닙니다.',
                followed=len(per_video), candidates=[dict(video_id=c['video_id'], title=c['title'], channel=c['channel'],
                                                         published=c['published'], query=c['query']) for c in proposed[:40]],
                comments=len(kept), analysed=len(ok), sentiments=dict(Counter(x['sentiment'] for x in ok.values())),
                topics=topics(list(ok)), videos=per_video,
                review_queue=dict(n=sum(1 for i, x in results.items() if x['flags'] and i in kept),
                                  reasons=dict(Counter(QUEUE_REASONS.get(f, f) for i, x in results.items() if i in kept for f in x['flags']))),
                last_run=info or {})


def analyse(state, provider=None, budget=None, call_model=None):
    """New comments only, with the adopted review model. Comments have no star rating."""
    provider = provider or default_provider()
    kept, results = jsonl(state / 'comments.jsonl'), jsonl(state / 'analysis.jsonl')
    todo = [c for i, c in kept.items() if c['text'].strip() and results.get(i, {}).get('status') != 'OK']
    info = dict(provider=provider, todo=len(todo), analysed=0, cost_usd=0.0)
    if not todo:
        return dict(info, status='UP_TO_DATE')
    if provider == 'off':
        return dict(info, status='OFF')
    if call_model is None and not provider_ready(provider):
        return dict(info, status='NO_PROVIDER')
    budget = float(os.environ.get('YOUTUBE_BUDGET_USD', 0.3)) if budget is None else budget
    out, log = review_agent.analyze([dict(id=c['id'], text=c['text'], rating=None) for c in todo], provider,
                                    budget_usd=budget, call=call_model)
    for x in out:
        results[x['id']] = dict(x, analysed_at=now())
    write_jsonl(state / 'analysis.jsonl', results)
    return dict(info, status='OK', analysed=sum(x['status'] == 'OK' for x in out), cost_usd=log['cost_usd'])


def refresh(state, key=None, provider=None, budget=None, fetch=http, call_model=None):
    state = Path(state)
    state.mkdir(parents=True, exist_ok=True)
    # The exported edition only permits mock tests until the operator has
    # confirmed source compliance, including approval for derived metrics.
    if fetch is http and os.environ.get('KBEAUTY_YOUTUBE_APPROVED') != '1':
        removed = purge(state)
        info = dict(at=now(), removed=removed)
        write_json(state / 'summary.json', dict(origin='YOUTUBE_COMMENTS', status='POLICY_PENDING', generated_at=now()))
        return dict(info, status='POLICY_PENDING')
    key = key if key is not None else secret('YOUTUBE_API_KEY')
    removed = purge(state)
    info = dict(at=now(), removed=removed)
    if not key:
        write_json(state / 'summary.json', summarize(state, 'NO_KEY', info))
        return dict(info, status='NO_KEY')
    try:
        last = json.loads((state / 'search.json').read_text())['at'] if (state / 'search.json').exists() else None
        weekly = last is None or ago(last, SEARCH_EVERY_DAYS)
        if weekly:
            info['proposed'] = propose(state, key, fetch)
        got = fetch_comments(state, key, fetch, full=weekly)
        info.update(added=got['added'], gone=got['gone'], ops=got['ops'])
        status = 'OK' if videos(state) and any(v['status'] == 'follow' for v in videos(state).values()) else 'NO_VIDEOS'
    except YouTubeError as e:
        info['error'] = e.reason
        status = 'ERROR'
    info['analysis'] = analyse(state, provider, budget, call_model)
    write_json(state / 'summary.json', summarize(state, status, info))
    return dict(info, status=status)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('operation', choices=['run', 'follow', 'drop'])
    ap.add_argument('state', type=Path)
    ap.add_argument('video', nargs='?')
    a = ap.parse_args()
    if a.operation == 'run':
        info = refresh(a.state)
        print(json.dumps({k: v for k, v in info.items() if k != 'ops'}, ensure_ascii=False))
    else:
        print(json.dumps(decide_video(a.state, a.video, a.operation), ensure_ascii=False))


if __name__ == '__main__':
    main()
