/* Local file evaluation. No network or storage; optional server analysis is a separate explicit action. */
(function(root){
'use strict';
const MAX_ROWS=500,MAX_BYTES=1024*1024;
const REQUIRED=['market','channel','product','review_date','text'];
const OPTIONAL=['rating','label','prediction','brand'];
const MARKETS=['US','KR','GB','JP','HK','TW','CA','OTHER'];
const LABELS=['긍정','부정','중립','복합'];
const EN={positive:'긍정',negative:'부정',neutral:'중립',mixed:'복합'};
function csv(text){
  let out=[],row=[],cell='',quoted=false,afterQuote=false;
  const flush=()=>{row.push(cell);cell='';afterQuote=false;};
  for(let i=0;i<text.length;i++){
    const c=text[i];
    if(quoted){if(c==='"'){if(text[i+1]==='"'){cell+='"';i++;}else{quoted=false;afterQuote=true;}}else cell+=c;continue;}
    if(afterQuote&&c!==','&&c!=='\n'&&c!=='\r')throw Error('CSV 따옴표 뒤 문자 오류');
    if(c==='"'){if(cell!==''||afterQuote)throw Error('CSV 따옴표 오류');quoted=true;}
    else if(c===',')flush();
    else if(c==='\n'||c==='\r'){if(c==='\r'&&text[i+1]==='\n')i++;flush();if(row.some(x=>x!==''))out.push(row);row=[];}
    else cell+=c;
  }
  if(quoted)throw Error('CSV 따옴표가 닫히지 않았습니다');
  flush();if(row.some(x=>x!==''))out.push(row);
  if(!out.length)throw Error('빈 CSV');
  const h=out.shift().map(x=>x.trim().toLowerCase());
  if(new Set(h).size!==h.length||h.some(x=>!REQUIRED.includes(x)&&!OPTIONAL.includes(x))||REQUIRED.some(x=>!h.includes(x)))throw Error('필수 열 또는 허용 열을 확인하세요: '+REQUIRED.join(', '));
  return out.map((r,i)=>{if(r.length!==h.length)throw Error((i+2)+'행 열 개수 오류');return Object.fromEntries(h.map((k,j)=>[k,r[j]]));});
}
function label(x){if(x==null||x==='')return null;const v=EN[String(x).trim().toLowerCase()]||String(x).trim();if(!LABELS.includes(v))throw Error('label/prediction 값은 positive, negative, neutral, mixed 또는 한국어 4종');return v;}
function validDate(s){if(!/^\d{4}-\d{2}-\d{2}$/.test(s))return false;const d=new Date(s+'T00:00:00Z');return !isNaN(d)&&d.toISOString().slice(0,10)===s&&s<=new Date().toISOString().slice(0,10);}
function validate(input){
  if(!Array.isArray(input)||input.length<1||input.length>MAX_ROWS)throw Error('1~500개 리뷰를 넣어 주세요');
  const seen=new Set(),rows=[];let duplicates=0;
  input.forEach((r,i)=>{
    if(!r||typeof r!=='object'||Array.isArray(r)||Object.keys(r).some(k=>!REQUIRED.includes(k)&&!OPTIONAL.includes(k)))throw Error((i+1)+'행: 지원하지 않는 열(작성자·이메일 등)은 삭제하세요');
    const market=String(r.market||'').trim().toUpperCase(),channel=String(r.channel||'').trim(),product=String(r.product||'').trim(),day=String(r.review_date||'').trim(),text=String(r.text||'').trim(),brand=String(r.brand||'성분에디터').trim();
    if(!MARKETS.includes(market)||!channel||channel.length>80||!product||product.length>160||!brand||brand.length>80||!validDate(day)||!text||text.length>5000)throw Error((i+1)+'행: 국가·채널·상품·날짜·텍스트 확인');
    if(/\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b|(?:\+?82[- .]?)?01[016789][- .]?\d{3,4}[- .]?\d{4}|\b\d{3}[- .]\d{3}[- .]\d{4}\b/i.test([text,channel,product,brand].join(' ')))throw Error((i+1)+'행: 연락처로 보이는 내용 제거 필요');
    const rating=r.rating==null||r.rating===''?null:Number(r.rating);
    if(rating!==null&&(!Number.isInteger(rating)||rating<1||rating>5))throw Error((i+1)+'행: 별점은 1~5 정수');
    const item={market,channel,product,review_date:day,text,brand,rating,label:label(r.label),prediction:label(r.prediction)};
    const key=JSON.stringify([market,channel,product,day,text,brand]);
    if(seen.has(key)){duplicates++;return;}seen.add(key);rows.push(item);
  });
  return {rows,duplicates};
}
function parse(text,filename){
  if(new TextEncoder().encode(text).length>MAX_BYTES)throw Error('파일 최대 1MB');
  text=text.replace(/^\uFEFF/,'');
  const input=/\.json$/i.test(filename)?JSON.parse(text):/\.csv$/i.test(filename)?csv(text):(()=>{throw Error('CSV 또는 JSON 파일을 선택하세요');})();
  return validate(input);
}
function baseline(text){
  const t=text.replace(/\bnot sticky\b/gi,'lightweight').replace(/\bnot (good|great|effective)\b/gi,'disappoint');
  const pos=/좋아|좋았|촉촉|만족|부드|재구매|빠른 흡수|love|great|good|hydrat|lightweight|soothing|works well/i.test(t);
  const neg=/따갑|트러블|자극|끈적|불편|아쉽|아쉬|부족|파손|disappoint|rash|irritat|sticky|burn|breakout|broken/i.test(t);
  return pos&&neg?'복합':pos?'긍정':neg?'부정':'중립';
}
const counts=()=>Object.fromEntries(LABELS.map(x=>[x,0]));
function evalRows(rows,pred){
  let n=0,correct=0;const matrix={};LABELS.forEach(a=>matrix[a]=counts());
  rows.forEach((r,i)=>{const p=pred(r,i);if(r.label&&p){n++;correct+=Number(r.label===p);matrix[r.label][p]++;}});
  return {n,correct,accuracy:n?correct/n:null,matrix};
}
function summarize(rows,duplicates=0){
  const totals=counts(),groups=new Map();
  for(const r of rows){const p=baseline(r.text);totals[p]++;const key=JSON.stringify([r.market,r.channel,r.brand,r.product]);if(!groups.has(key))groups.set(key,{market:r.market,channel:r.channel,brand:r.brand,product:r.product,n:0,counts:counts()});const g=groups.get(key);g.n++;g.counts[p]++;}
  return {origin:'USER_STATIC_EVALUATION',n:rows.length,duplicates,days:[...rows.map(r=>r.review_date)].sort().filter((_,i,a)=>i===0||i===a.length-1),baseline:totals,groups:[...groups.values()],evaluation:evalRows(rows,r=>baseline(r.text)),provided:evalRows(rows,r=>r.prediction)};
}
const api={parse,validate,summarize,baseline,MAX_ROWS,MAX_BYTES};
if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.KBeautyReviewImport=api;
})(typeof globalThis!=='undefined'?globalThis:this);
