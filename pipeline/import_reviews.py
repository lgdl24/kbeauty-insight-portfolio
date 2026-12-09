"""Evaluate explicitly approved static reviews with the existing agent; aggregate only.
Input is ephemeral stdin. No storage, no live strategy integration.
"""
import json
import re
import sys
from datetime import date
from collections import Counter

REQUIRED={"market","channel","product","review_date","text"}
ALLOWED=REQUIRED|{"brand","rating","label","prediction"}
MARKETS={"US","KR","GB","JP","HK","TW","CA","OTHER"}
LABELS=("긍정","부정","중립","복합")
CONTACT=re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b|(?:\+?82[- .]?)?01[016789][- .]?\d{3,4}[- .]?\d{4}|\b\d{3}[- .]\d{3}[- .]\d{4}\b",re.I)

def validate(rows):
    if not isinstance(rows,list) or not 1<=len(rows)<=500: raise ValueError("row limit")
    out=[];seen=set()
    for r in rows:
        if not isinstance(r,dict) or not REQUIRED<=r.keys() or not set(r)<=ALLOWED: raise ValueError("invalid schema")
        if r["market"] not in MARKETS: raise ValueError("invalid market")
        for k,limit in {"channel":80,"product":160,"text":5000}.items():
            if not isinstance(r[k],str) or not r[k].strip() or len(r[k])>limit or CONTACT.search(r[k]):raise ValueError("invalid or sensitive value")
        brand=r.get("brand","성분에디터")
        if not isinstance(brand,str) or len(brand)>80 or CONTACT.search(brand):raise ValueError("invalid brand")
        stamp=date.fromisoformat(r["review_date"])
        if stamp>date.today() or stamp.isoformat()!=r["review_date"]:raise ValueError("date")
        rating=r.get("rating")
        if rating is not None and (type(rating)!=int or not 1<=rating<=5):raise ValueError("rating")
        label=r.get("label")
        if label is not None and label not in LABELS:raise ValueError("label")
        key=tuple(r[k] for k in ("market","channel","product","review_date","text"))+(brand,)
        if key in seen:continue
        seen.add(key);out.append(dict(r,id=str(len(out)+1),rating=rating,label=label,brand=brand))
    return out

def evaluate(rows, analyze=None):
    if analyze is None:
        from review_agent import analyze
    rows=validate(rows)
    # A label and source metadata never enter the model prompt.
    inputs=[{k:r[k] for k in ("id","text","rating")} for r in rows]
    results,log=analyze(inputs,"claude-cli:haiku",budget_usd=0.20)
    ok=[r for r in results if r["status"]=="OK"]
    by={r["id"]:r for r in rows}
    evaluated=[(by[r["id"]]["label"],r["sentiment"]) for r in ok if by[r["id"]]["label"] is not None]
    matrix={a:{p:0 for p in LABELS} for a in LABELS}
    for a,p in evaluated:matrix[a][p]+=1
    sentiments=Counter(x["sentiment"] for x in ok)
    topics=Counter(a["topic"] for r in ok for a in r.get("aspects",[]))
    flags=Counter(f for r in ok for f in r.get("flags",[]))
    return dict(origin="USER_STATIC_EVALUATION",provider="claude-cli:haiku",n=len(rows),analysed=len(ok),failed=len(rows)-len(ok),
        label_n=len(evaluated),label_accuracy=(sum(a==p for a,p in evaluated)/len(evaluated) if evaluated else None),
        matrix=matrix,sentiments=dict(sentiments),topics=dict(topics),flags=dict(flags),cost_usd=log.get("cost_usd",0))

if __name__=="__main__":
    try:
        raw=sys.stdin.buffer.read(1024*1024+1)
        if len(raw)>1024*1024:raise ValueError("request limit")
        data=json.loads(raw)
        if data.get("approved") is not True:raise ValueError("approval required")
        print(json.dumps(evaluate(data["rows"]),ensure_ascii=False))
    except Exception:
        print(json.dumps({"error":"검증 또는 분석 실패. 입력 형식과 Claude CLI 설정을 확인하세요."},ensure_ascii=False));sys.exit(2)
