# 성분에디터 중심 AX 개선 (2026-12-09)

## 시장 우선순위의 근거
- 메리츠증권 2026-05-18 화장품 기업 업데이트 p.11 (자료: 올리브인터내셔널): 2025년 성분에디터 미국 약 40%, 국내 약 42%; 콜라겐 마스크에서 세럼·크림·펩타이드로 확장, 북미 Amazon/TikTok Shop/B2B, 영국 확장. [리포트](https://www.hankyung.com/koreamarket/consensus/pdf/2026-05-9c13cd38b557d1bec03602659a9ea086#page=11)
- [채용공고](https://oliveinter.ninehire.site/job_posting/wBd8EE9l): 글로벌 고객 리뷰, 경쟁·시장 에이전트, 리서치 및 보고 자동화, AI 비교·평가, 사람 최종 판단.
- 그룹의 일본 사업은 밀크터치 중심이라는 2026-09-30 보도. 일본을 성분에디터의 핵심 매출 시장이라고 가정하지 않는다. [기사](https://ktnews.com/news/articleView.html?idxno=148944&replyAll=&reply_sc_order_by=C)
- 한국 공식몰을 확인했다([공식몰](https://sungboon.com/), [약관](https://sungboon.com/member/agreement.html), [robots](https://sungboon.com/robots.txt)). robots는 상품 페이지와 리뷰 게시판 첫 페이지를 허용하고 리뷰 페이지네이션, 회원·API 경로를 막는다. 2026-12-10부터 상품 10개와 리뷰 첫 페이지를 매일 수집한다(`pipeline/sources.py`, `own_reviews.py`, 결정 기록 참고).

## 실제로 실행되는 구조
- 공개판: Wikimedia (글로벌 영어 성분 문서 조회)와 GDELT (브랜드 기사 매체 소재국) 공식 API로 한 번씩 일일 조회; 실패 시 이전 실측 보존, 미수집은 NULL로 처리. GDELT 실제 성공 및 14일 커버리지를 확인해야 변화율을 사용한다. 구매·매출·시장 점유율이 아니다.
- 승인 원천: 미국/한국/영국 주요 판매 채널의 비식별 리뷰를 CSV 또는 JSON으로 평가. 입력은 브라우저 메모리에만 있고 정적 평가 표본은 라이브 전략 집계와 분리한다.
- 한국 공식몰: 매일 최신화 때 상품 페이지의 표시 가격·재고·평점·리뷰 수와 리뷰 게시판 첫 페이지를 2초 간격으로 읽는다. 리뷰 원문은 로컬 `state/`에만 두고 공개 화면에는 집계만 올린다. 401/403/429는 차단으로 보고 재시도하지 않는다.
- YouTube: 정책 승인 전 비활성화. KBEAUTY_YOUTUBE_APPROVED=1은 정책 승인과 개인정보처리방침 검토 이후에만 설정한다.
- 2026-12-10 이전 밀크터치 관측·리뷰·브리핑은 기록으로 보존하고, 그 뒤 브리핑은 성분에디터 데이터로 만든다.

## 직접 데이터 검증
리뷰 탭의 CSV 예시 내려받기를 활용한다. 필수 열: market,channel,product,review_date,text. 선택 열: brand,rating,label,prediction. 1MB/500건 한도. 표본 정답(label)이 없으면 정확도 미계산. 규칙 기반 결과는 LLM이 아니다. 제공된 모델 예측을 라벨과 대조할 수 있으며 로컬 LLM 호출은 개인정보 제거, 권한 확인을 클릭한 경우에만 기존 Haiku로 실행한다(최대 $0.20 설정). 집계 외 모델 응답·평가 원문을 공개하지 않는다.

## 공개 소스 검증
```sh
python3 pipeline/test_strategy.py
python3 pipeline/tests.py
node --test examples/review-import.test.mjs
python3 examples/offline_demo.py
```

공개 소스는 오프라인 테스트 중심입니다. 운영 서버 전체는 비공개이며, 배포 화면은 [공개 대시보드](https://lgdl24.github.io/kbeauty-insight/)에서 확인할 수 있습니다. 아래 명령은 운영자가 승인한 원천에 대해서만 사용합니다.

공개 데이터만 갱신: `python3 pipeline/strategy_market.py state/live/strategy-live.json`
공개 배포는 오픈 API와 재이용 허용 집계만 포함. 비공개 원본과 실제 로컬 업로드 파일을 절대로 푸시하지 않는다.

## 한계
미국·영국 판매/리뷰의 승인 원천 미확보(한국은 공식몰 공개 페이지만). GDELT의 낮은 커버리지 또는 요청 실패는 별도 상태. 국가별 매출 비중은 2025년 참고 근거. 모델 평가와 실제 업무 효과를 구분하며 한국어/미국 타겟 사람 라벨은 운영자가 제공할 필요가 있다.
