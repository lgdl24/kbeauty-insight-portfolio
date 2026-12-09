"""Sungboon Editor strategy signals. Open APIs are the only public scheduled sources.

US/KR are the primary markets based on 2025 company-supplied brand sales mix
reported in May 2026. Source-country news != customers, demand or sales.
Store observations are private, optional, separate from open public signals.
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
from urllib.robotparser import RobotFileParser
from zoneinfo import ZoneInfo
import os

UA = "KBeautyInsightPortfolio/2.0 (+https://github.com/lgdl24/kbeauty-insight-portfolio)"
MARKETS = {
    "US": ("미국", "US", "핵심·해외 성장", ["Amazon US", "TikTok Shop US", "Target", "Ulta Beauty"]),
    "KR": ("한국", "KS", "핵심·기반 시장", ["성분에디터 공식몰", "올리브영"]),
    "GB": ("영국", "UK", "성장 후보", ["TikTok Shop UK", "Pure Seoul", "Superdrug"]),
}
PRODUCTS = {
    "449": ("딥 콜라겐 파워부스팅 마스크", "콜라겐"),
    "170": ("그린토마토 포어 리프팅 앰플 플러스", "그린토마토"),
    "360": ("실크 펩타이드 인텐시브 리프팅 앰플", "펩타이드"),
}
WIKI = {"Collagen":"콜라겐", "Tomato":"토마토", "Peptide":"펩타이드",
        "Nicotinamide_mononucleotide":"NMN","Epidermal_growth_factor":"EGF"}
GD = "https://api.gdeltproject.org/api/v2/doc/doc"
WP = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/"
OFFICIAL = "https://sungboon.com"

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
    with urlopen(Request(url,headers={"User-Agent":UA,"Accept":accept}),timeout=18) as r:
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
def news_rows(country, start,end,fetch=fetch_json):
    query='("Sungboon Editor" OR "Sungbooneditor") sourcecountry:'+country
    u=GD+"?"+urlencode({"query":query,"mode":"TimelineVolRaw","format":"json",
       "startdatetime":start.strftime("%Y%m%d")+"000000","enddatetime":end.strftime("%Y%m%d")+"235959"})
    d=fetch(u)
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
    for i,(key,provider,target,fn) in enumerate(tasks):
        prev=old.get("series",{}).get(key,{})
        try:
            incoming=fn()
            merged={r["day"]:r for r in prev.get("rows",[])}
            merged.update({r["day"]:r for r in incoming})
            rows=sorted(merged.values(),key=lambda x:x["day"])[-90:]
            complete=len(incoming)==30
            observed_complete=complete
            data["series"][key]=dict(provider=provider,target=target,status="OK" if complete and observed_complete else "PARTIAL",checked_at=now(),last_success_at=now(),rows=rows,week=week_stats(rows,end) if complete else None)
        except Exception as exc:
            data["series"][key]=dict(provider=provider,target=target,status="FAILED",checked_at=now(),last_success_at=prev.get("last_success_at"),
                rows=prev.get("rows",[]),week=None,error=("HTTP "+str(exc.code)) if isinstance(exc,HTTPError) else type(exc).__name__)
        if i<len(tasks)-1: pause(6 if provider=="GDELT" else 1)
    data["status"]="OK" if all(v["status"]=="OK" for v in data["series"].values()) else "PARTIAL" if any(v["status"] in ("OK","PARTIAL") for v in data["series"].values()) else "ALL_FAILED"
    atomic(path,data)
    return data

def approved_store_snapshot(path, get=request, pause=time.sleep, permitted=False):
    """Private store monitor. Explicit approval required; no review text or names.
    Stop on blocked paths, throttling, changed markup, absent fields. No bypass.
    """
    if not permitted: raise PermissionError("Review source and reuse permission first; use explicit local approval.")
    from sources import cafe24
    robots=RobotFileParser(); robots.set_url(OFFICIAL+"/robots.txt")
    robots.parse(get(OFFICIAL+"/robots.txt","text/plain").splitlines())
    old=load(path,{"observations":[]})
    rows={(r["day"],r["product_no"]):r for r in old.get("observations",[])}
    health=[]; stamp=now(); day=datetime.now(ZoneInfo("Asia/Seoul")).date().isoformat()
    for no,(name,line) in PRODUCTS.items():
        u=OFFICIAL+"/product/detail.html?product_no="+no
        try:
            if not robots.can_fetch(UA,u): raise PermissionError("robots disallows")
            v=cafe24(get(u,"text/html"),no)
            if not 0<v["sale_price"]<=v["price"]<10000000 or v["rating"] is not None and not 0<=v["rating"]<=5 or v["review_count"] is not None and v["review_count"]<0: raise ValueError("value range")
            row={"day":day,"product_no":no,"product":name,"line":line,"market":"KR","currency":"KRW","source":u,"observed_at":stamp,
                 **{k:v[k] for k in ("sale_price","list_price_known","in_stock","rating","review_count")}}
            row["price"]=v["price"] if v["list_price_known"] else None
            rows[(day,no)]=row;health.append({"product_no":no,"status":"OK"})
        except Exception as exc:
            health.append({"product_no":no,"status":"FAILED","error":type(exc).__name__})
            if isinstance(exc,HTTPError) and exc.code in (401,403,429): break
        pause(3)
    data={"origin":"LOCAL_OFFICIAL_OBSERVATIONS","checked_at":stamp,"observations":list(rows.values()),"operations":health}
    atomic(path,data)
    return data

if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("path",type=Path);ap.add_argument("--approved-store",action="store_true")
    args=ap.parse_args()
    data=approved_store_snapshot(args.path,permitted=os.environ.get("KBEAUTY_OFFICIAL_SOURCE_APPROVED")=="1") if args.approved_store else refresh(args.path)
    print(json.dumps({"origin":data["origin"],"status":data.get("status","LOCAL_ONLY")},ensure_ascii=False))
