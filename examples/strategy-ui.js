/* Strategy and static review evaluation. Render text via textContent, never data-generated HTML. */
(()=>{
'use strict';
const $=id=>document.getElementById(id), make=(tag,txt,cls)=>{const n=document.createElement(tag);if(txt!=null)n.textContent=txt;if(cls)n.className=cls;return n;};
const read=id=>$(id)?JSON.parse($(id).textContent):null;
const local=['127.0.0.1','localhost','[::1]'].includes(location.hostname);
const num=v=>v==null?'—':Number(v).toLocaleString('ko-KR',{maximumFractionDigits:1});
const pct=v=>v==null?'—':num(v*100)+'%';
const metric=(title,value,note)=>{const d=make('div',null,'fig'),dt=make('dt',title),dd=make('dd');dd.append(make('b',value),make('small',note));d.append(dt,dd);return d;};
function table(id,heads,rows){const n=$(id);if(!n)return;const tr=make('tr');heads.forEach(x=>{const e=make('th',x);e.scope='col';tr.append(e);});const h=make('thead');h.append(tr);const b=make('tbody');for(const row of rows){const r=make('tr');row.forEach(x=>{const td=make('td');if(x instanceof Node)td.append(x);else td.textContent=x??'—';r.append(td);});b.append(r);}n.replaceChildren(h,b);}
function link(url,label){const a=make('a',label);if(/^https:\/\//.test(url))a.href=url;a.rel='noopener';a.target='_blank';return a;}
async function get(url){try{const r=await fetch(url,{cache:'no-store'});return r.ok?await r.json():null;}catch{return null;}}
function market(){
 const ref=read('d-market-ref');let live=read('d-market-live'),decisions={};if(!ref||!live)return;
 $('marketMix').replaceChildren(...ref.sales_mix.map(r=>metric(r.label,'약 '+r.share+'%','2025년 · 브랜드 매출')));
 table('marketMatrix',['시장','우선순위','근거','주요 채널','전략 검토','데이터 경로'],ref.markets.map(r=>[r.name,r.priority,r.reason,r.channels,r.decision,r.data]));
 $('marketEvidence').append('출처 ',link(ref.source_url,ref.source),' · ',link(ref.job_url,'AI 비즈니스 전략 공고'));
 const live0=read('d-live')||{},own=(live0.ownstore_daily||[]).filter(r=>(live0.stores?.[r.store]?.role)==='own'),last=own.map(r=>r.day).sort().at(-1),today=own.filter(r=>r.day===last);
 table('marketProductTable',['상품','상품군','정가','판매가','표시 할인','재고','표시 평점','표시 리뷰','관측일'],today.slice().sort((a,b)=>(b.review_count??-1)-(a.review_count??-1)).map(r=>[link(r.url,r.name),r.kind,r.list_price_known?num(r.price)+'원':'확인 불가',num(r.sale_price)+'원',r.list_price_known?num(r.discount_pct)+'%':'—',r.in_stock?'구매 가능':'품절 표시',r.rating==null?'—':r.rating.toFixed(1),num(r.review_count),r.day]));
 $('marketProductNote').textContent=today.length?last+' 관측 · 관측 '+new Set(own.map(r=>r.day)).size+'일째 · 같은 날은 마지막 값으로 덮어씁니다.':'아직 관측이 없습니다. 이 컴퓨터에서 최신화를 누르면 수집합니다.';
 if(!today.length){const c=$('st-market-products');if(c){c.className='st none';c.textContent='데이터 부족';}}
 const seriesKey=k=>k.startsWith('news/')?(ref.markets.find(r=>r.id===k.split('/')[1])?.name||k)+' · 브랜드 기사':({'Collagen':'콜라겐','Tomato':'토마토','Peptide':'펩타이드','Nicotinamide_mononucleotide':'NMN','Epidermal_growth_factor':'EGF'}[k.split('/')[1]]||k)+' · 문서 조회';
 const status={OK:'갱신 성공',SEED:'기존 실측',FAILED:'수집 실패',NOT_RUN:'미실행',PARTIAL:'부분 성공',ALL_FAILED:'모든 원천 실패',NO_MATCHES:'조회 성공 · 일치 기사 없음',RATE_LIMITED:'요청 제한(429) · 이전 값 유지',SKIPPED:'요청 제한으로 이번 실행 건너뜀'};
 function draw(d){
  live=d;const ss=Object.entries(d.series||{});$('marketStatus').textContent=status[d.status]||d.status;
  $('marketStatus').className='st '+(d.status==='OK'?'real':'pending');
  $('marketCoverage').replaceChildren(metric('우선 시장','미국 · 한국','2025년 약 82% 합산'),metric('브랜드 기사 조회 성공',num(ss.filter(([k,v])=>k.startsWith('news/')&&['OK','PARTIAL','NO_MATCHES'].includes(v.status)).length)+' / 3','이번 실행 · 매체 소재국, 수요 아님'),metric('성분 문서 관측',num(ss.filter(([k,v])=>k.startsWith('wiki/')&&v.rows?.length).length)+' / 5','글로벌 보조 지표'));
  $('freshness').textContent='성분에디터 공개 데이터 · '+(d.checked_at?new Date(d.checked_at).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'}):'미실행')+' KST';
  $('marketLast').textContent='최근 실행 '+(d.checked_at?new Date(d.checked_at).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'})+' KST':'미실행')+' · 실패 시 이전 데이터 보존';
  table('marketSignals',['신호','상태','실제 관측일 수','마지막 성공','최근 7일','직전 7일','변화율'],ss.map(([k,v])=>[seriesKey(k),status[v.status]||v.status,num(v.rows?.length||0),v.last_success_at?new Date(v.last_success_at).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'}):'—',num(v.week?.current),num(v.week?.prior),v.week?.change_pct==null?'—':num(v.week.change_pct)+'%']));
  const selected=$('marketSeries').value;$('marketSeries').replaceChildren(...ss.map(([k])=>{const o=make('option',seriesKey(k));o.value=k;return o;}));if(ss.some(([k])=>k===selected))$('marketSeries').value=selected;
  history();
  const alerts=$('marketAlerts');alerts.replaceChildren();let count=0;
  for(const [key,v] of ss){if(v.status!=='OK'||!v.week||v.week.prior<=0||Math.abs(v.week.change_pct||0)<(key.startsWith('news/')?50:25)||(key.startsWith('news/')&&Math.max(v.week.current,v.week.prior)<5))continue;
   const art=make('article',null,'card');art.append(make('span',key.startsWith('news/')?'국가별 기사 신호 · 검토 대기':'성분 관심 · 보조 신호','st pending'),make('h3',seriesKey(key)+' 변화'),make('p','직전 7일 '+num(v.week.prior)+' → 최근 7일 '+num(v.week.current)+'; '+num(v.week.change_pct)+'%.'));
   art.append(make('p',key.startsWith('news/')?'전략기획: 기사 맥락과 채널별 승인 판매·고객 데이터를 확인한 뒤 우선순위 판단.':'마케팅: 성분 일반 관심의 변화가 브랜드나 상품 수요인지 실제 채널 데이터로 검증.'));
   art.append(make('p','규칙 기반 제안 · 원인과 매출은 미확인. 실제 업무 판단은 사람이 수행합니다.','fine'));
   if(local){
     const id=key+'|'+v.rows.at(-1).day+'|'+v.week.current+'|'+v.week.prior;
     const label=make('p',decisions[id]?'최근 판단: '+decisions[id].decision+' · '+decisions[id].note:'검토 대기','fine');
     const input=make('textarea');input.rows=2;input.maxLength=500;input.placeholder='판단 메모 (반려 필수)';input.setAttribute('aria-label','판단 메모');input.value=decisions[id]?.note||'';
     const controls=make('div',null,'tools');for(const [decision,t] of [['approve','승인'],['hold','보류'],['reject','반려']]){
      const b=make('button',t,'ghost');b.type='button';b.addEventListener('click',async()=>{try{if(decision==='reject'&&!input.value.trim())throw Error('반려 사유가 필요합니다');b.disabled=true;const r=await fetch('/api/strategy/decision',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id,decision,note:input.value})});const out=await r.json();if(!r.ok)throw Error(out.error);decisions[id]=out;label.textContent='최근 판단: '+t+' · '+out.note;}catch(e){label.textContent=e.message;}finally{b.disabled=false;}});controls.append(b);}
     art.append(label,input,controls);
   }
   alerts.append(art);count++;
  }
  if(!count)alerts.append(make('div','판정할 수 있는 최근 데이터가 부족하거나 기준을 넘은 변화가 없습니다. 미수집을 0건으로 해석하지 않습니다.','empty'));
 }
 function history(){const v=live.series?.[$('marketSeries').value];table('marketHistory',['날짜','관측값','단위'],(v?.rows||[]).slice().reverse().map(r=>[r.day,num(r.value),v.provider==='GDELT'?'기사 건수':'문서 조회']));}
 $('marketSeries').addEventListener('change',history);
 draw(live);
 const fresh=async()=>{const base=location.hostname.endsWith('.github.io')?'https://raw.githubusercontent.com/'+location.hostname.split('.')[0]+'/'+location.pathname.split('/')[1]+'/main/strategy-live.json':'./strategy-live.json';const d=await get(local?'/api/strategy':base);if(d?.origin==='OPEN_STRATEGY_SIGNALS'&&d.scope==='SUNGBOON_EDITOR'&&d.checked_at>=live.checked_at)draw(d);};
 fresh();
 if(local)get('/api/strategy/decisions').then(d=>{if(d?.origin==='LOCAL_STRATEGY_DECISIONS'){decisions=Object.fromEntries(d.decisions.map(x=>[x.id,x]));draw(live);}});
}
function importer(){
 const api=globalThis.KBeautyReviewImport;if(!api||!$('importFile'))return;
 const input=$('importFile'),consent=$('importConsent'),run=$('importAnalyze');let current=null,version=0,busy=false;
 const sync=()=>{run.disabled=!current||!consent.checked||busy;};
 const clear=()=>{version++;current=null;busy=false;input.value='';consent.checked=false;$('importFigs').replaceChildren();$('importAIFigs').replaceChildren();$('importAIStatus').textContent='';$('importStatus').textContent='파일을 선택하면 유효성 검사와 집계가 시작됩니다.';$('importResult').hidden=true;sync();};
 $('importClear').addEventListener('click',clear);consent.addEventListener('change',sync);
 $('importLocal').hidden=!local;
 $('importTemplate').addEventListener('click',()=>{const csv='market,channel,brand,product,review_date,rating,text,label,prediction\nUS,EXAMPLE,성분에디터,합성 테스트 상품,2025-01-01,5,"Love the lightweight texture",positive,positive\nKR,EXAMPLE,성분에디터,합성 테스트 상품,2025-01-02,2,"끈적이고 불편해요",negative,negative\n';const u=URL.createObjectURL(new Blob(['\ufeff'+csv],{type:'text/csv;charset=utf-8'}));const a=make('a');a.href=u;a.download='review-import-synthetic-template.csv';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);});
 input.addEventListener('change',async()=>{const file=input.files?.[0],v=++version;current=null;busy=false;consent.checked=false;$('importFigs').replaceChildren();$('importAIFigs').replaceChildren();$('importAIStatus').textContent='';$('importResult').hidden=true;sync();if(!file)return;try{if(file.size>api.MAX_BYTES)throw Error('파일 최대 1MB');const p=api.parse(await file.text(),file.name);if(v!==version)return;current=p;const s=api.summarize(p.rows,p.duplicates);$('importStatus').textContent='검증용 '+s.n+'건 처리 완료. 파일은 브라우저 메모리에만 있습니다. 새로고침하면 사라집니다.';$('importFigs').replaceChildren(metric('유효 리뷰',num(s.n)+'건','중복 '+s.duplicates+'건 제외'),metric('사람 라벨',num(s.evaluation.n)+'건','정답이 있는 행만 평가'),metric('규칙 기준선',pct(s.evaluation.accuracy),'LLM 결과 아님'),metric('제공된 모델 결과',pct(s.provided.accuracy),'비교 가능 '+s.provided.n+'건'));
  table('importTable',['국가','채널','브랜드','상품','리뷰','긍정','부정','중립','복합'],s.groups.map(g=>[g.market,g.channel,g.brand,g.product,g.n,g.counts.긍정,g.counts.부정,g.counts.중립,g.counts.복합]));
  table('importEvalTable',['분석 기준','평가 수','일치 수','정확도'],[['규칙 기준선',s.evaluation.n,s.evaluation.correct,pct(s.evaluation.accuracy)],['업로드한 모델 예측',s.provided.n,s.provided.correct,pct(s.provided.accuracy)]]);
  $('importResult').hidden=false;sync();}catch(e){if(v!==version)return;$('importStatus').textContent='입력 실패: '+e.message;}});
 run.addEventListener('click',async()=>{if(!current||!consent.checked||busy||!local)return;
  const v=version;busy=true;sync();$('importAIStatus').textContent='검증 중… 기존 채택 모델 요청을 실행합니다.';
  try{const r=await fetch('/api/import/evaluate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({approved:true,rows:current.rows})});const d=await r.json();if(v!==version)return;if(!r.ok||d.origin!=='USER_STATIC_EVALUATION')throw Error(d.error||'분석 실패');$('importAIStatus').textContent='Haiku 분석 완료 · 전략 데이터에는 포함하지 않습니다.';$('importAIFigs').replaceChildren(metric('성공',num(d.analysed)+' / '+d.n,'실패 '+d.failed+'건'),metric('정답 일치',pct(d.label_accuracy),'라벨 평가 '+d.label_n+'건'),metric('모델 비용','$'+num(d.cost_usd),'실행 로그 기준'),metric('검토 플래그',num(Object.values(d.flags||{}).reduce((a,b)=>a+b,0)),'원문·개인정보 발행 없음'));}catch(e){if(v===version)$('importAIStatus').textContent=e.message;}finally{if(v===version){busy=false;sync();}}});
}
if(document.body.dataset.page==='market')market();else if(document.body.dataset.page==='reviews')importer();
})();
