"""Sungboon Editor strategy signals. Open APIs are the only public scheduled sources.

US/KR are the primary markets based on 2025 company-supplied brand sales mix
reported in May 2026. Source-country news != customers, demand or sales.
The brand's own store (sungboon.com) is read daily by the main collector (sources.py), not here.
"""
import argparse
import json
import re
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError
from urllib.parse import quote, urlencode, urlparse
from urllib.request import Request, urlopen
import os

UA = "KBeautyInsightPortfolio/2.0 (+https://github.com/lgdl24/kbeauty-insight-portfolio)"
MARKETS = {
    "US": ("미국", "US", "핵심·해외 성장", ["Amazon US", "TikTok Shop US", "Target", "Ulta Beauty"]),
    "KR": ("한국", "KS", "핵심·기반 시장", ["성분에디터 공식몰", "올리브영"]),
    "GB": ("영국", "UK", "성장 후보", ["TikTok Shop UK", "Pure Seoul", "Superdrug"]),
}
WIKI = {"Collagen":"콜라겐", "Tomato":"토마토", "Peptide":"펩타이드",
        "Nicotinamide_mononucleotide":"NMN","Epidermal_growth_factor":"EGF"}
GD = "https://api.gdeltproject.org/api/v2/doc/doc"
WP = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/"

def now(): return datetime.now(timezone.utc).isoformat()
def atomic(path, data):
    path=Path(path);path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w",encoding="utf-8",dir=path.parent,delete=False) as f:
        json.dump(data,f,ensure_ascii=False,allow_nan=False,indent=2)
        tmp=f.name
    os.replace(tmp,path)
def load(path, default):
    try: return json.loads(Path(path).read_text())
    except FileNotFoundError: return default
def request(url, accept="application/json"):
    with urlopen(Request(url,headers={"User-Agent":UA,"Accept":accept}),timeout=40) as r:
        # Never follow a store redirect into a different origin/private path.
        if urlparse(r.geturl()).hostname != urlparse(url).hostname:
            raise ValueError("unexpected redirect")
        body=r.read(4*1024*1024+1)
        if len(body)>4*1024*1024: raise ValueError("response too large")
        return body.decode("utf-8","replace")
def fetch_json(url): return json.loads(request(url))
def week_stats(rows, end):
    by={r["day"]:r["value"] for r in rows}
    a=[by.get((end-timedelta(days=i)).isoformat()) for i in range(7)]
    b=[by.get((end-timedelta(days=i)).isoformat()) for i in range(7,14)]
    if None in a or None in b: return None
    current,prior=sum(a),sum(b)
    return {"current":current,"prior":prior,"change":current-prior,
            "change_pct":round((current/prior-1)*100,1) if prior else None}
def wiki_rows(topic, start, end, fetch=fetch_json):
    u=WP+quote(topic)+"/daily/"+start.strftime("%Y%m%d")+"/"+end.strftime("%Y%m%d")
    out={}
    for r in fetch(u)["items"]:
        day=datetime.strptime(r["timestamp"],"%Y%m%d%H").date()
        if r.get("article")!=topic or r.get("project")!="en.wikipedia" or not start<=day<=end or type(r["views"]) is not int or r["views"]<0 or day in out:
            raise ValueError("invalid Wikimedia observation")
        out[day]={"day":day.isoformat(),"value":r["views"]}
    if not out: raise ValueError("empty response")
    return sorted(out.values(),key=lambda x:x["day"])
class NoMatches(Exception):
    """GDELT answered and found no article for the query."""


def news_rows(country, start,end,fetch=fetch_json):
    query='("Sungboon Editor" OR "Sungbooneditor") sourcecountry:'+country
    u=GD+"?"+urlencode({"query":query,"mode":"TimelineVolRaw","format":"json",
       "startdatetime":start.strftime("%Y%m%d")+"000000","enddatetime":end.strftime("%Y%m%d")+"235959"})
    d=fetch(u)
    if not isinstance(d,dict): raise ValueError("unexpected GDELT response")
    # A valid answer with no timeline means no matching articles: that is a result, not a failure,
    # and it is not turned into zero counts either.
    if not d.get("timeline") or all(not s.get("data") for s in d["timeline"]): raise NoMatches()
    # Do not use the total-news denominator (norm) or other series as brand counts.
    series=[s for s in d.get("timeline",[]) if "article" in s.get("series","").lower() and "norm" not in s.get("series","").lower()]
    if len(series)!=1: raise ValueError("unexpected GDELT raw series")
    rows={}
    for r in series[0]["data"]:
        day=datetime.strptime(r["date"][:8],"%Y%m%d").date()
        n=r["value"]
        if not start<=day<=end: continue
        if day in rows or isinstance(n,bool) or not isinstance(n,(int,float)) or n<0 or n!=int(n): raise ValueError("invalid GDELT observation")
        rows[day]={"day":day.isoformat(),"value":int(n)}
    if not rows: raise ValueError("empty response")
    return sorted(rows.values(),key=lambda x:x["day"])
def refresh(path, fetch=fetch_json, pause=time.sleep, today=None):
    end=(today or datetime.now(timezone.utc).date())-timedelta(days=1)
    start=end-timedelta(days=29)
    old=load(path,{"series":{}})
    data={"origin":"OPEN_STRATEGY_SIGNALS","scope":"SUNGBOON_EDITOR","checked_at":now(),"series":{}}
    tasks=[("wiki/"+t, "WIKIMEDIA", t, lambda t=t:wiki_rows(t,start,end,fetch)) for t in WIKI]
    tasks += [("news/"+k,"GDELT",k,lambda c=c:news_rows(c,start,end,fetch)) for k,(_,c,_,_) in MARKETS.items()]
    throttled=False
    for i,(key,provider,target,fn) in enumerate(tasks):
        prev=old.get("series",{}).get(key,{})
        keep=dict(provider=provider,target=target,checked_at=now(),last_success_at=prev.get("last_success_at"),rows=prev.get("rows",[]),week=None)
        if provider=="GDELT" and throttled:
            # GDELT asked us to slow down: send nothing more to it in this run.
            data["series"][key]=dict(keep,status="SKIPPED",error="GDELT 429 earlier in this run")
            continue
        try:
            incoming=fn()
            merged={r["day"]:r for r in prev.get("rows",[])}
            merged.update({r["day"]:r for r in incoming})
            rows=sorted(merged.values(),key=lambda x:x["day"])[-90:]
            # The newest day can lag (Wikimedia publishes a day's counts some hours later): compare the latest
            # two complete weeks that end on the newest observed day, and call it current if that day is at most one behind.
            last=date.fromisoformat(incoming[-1]["day"])
            week=week_stats(rows,last)
            data["series"][key]=dict(provider=provider,target=target,status="OK" if week and (end-last).days<=1 else "PARTIAL",checked_at=now(),last_success_at=now(),through=last.isoformat(),rows=rows,week=week)
        except NoMatches:
            data["series"][key]=dict(keep,status="NO_MATCHES",last_success_at=now())
        except Exception as exc:
            code=exc.code if isinstance(exc,HTTPError) else None
            throttled=throttled or (provider=="GDELT" and code==429)
            data["series"][key]=dict(keep,status="RATE_LIMITED" if code==429 else "FAILED",
                error=("HTTP "+str(code)) if code else type(exc).__name__)
        if i<len(tasks)-1: pause(6 if provider=="GDELT" else 1)
    done=("OK","PARTIAL","NO_MATCHES")
    data["status"]="OK" if all(v["status"] in ("OK","NO_MATCHES") for v in data["series"].values()) else "PARTIAL" if any(v["status"] in done for v in data["series"].values()) else "ALL_FAILED"
    atomic(path,data)
    return data

if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("path",type=Path)
    data=refresh(ap.parse_args().path)
    print(json.dumps({"origin":data["origin"],"status":data["status"]},ensure_ascii=False))
