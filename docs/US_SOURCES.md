# 미국 VOC·경쟁 데이터 원천 검토 (2026-12-10)

성분에디터 매출의 약 40%가 미국(2025년, `AX_V2_MARKET.md`)이라 미국 고객 반응과 경쟁 상품 데이터를 가장 먼저 붙이려 했다. 원칙은 같다. 공식 API, 약관이 허용하는 공개 페이지, 회사가 승인한 내보내기 파일만 쓰고, 자동 수집 권한이 없는 곳은 "미연결"로 표시한다. 차단을 우회하거나 데이터를 지어내지 않는다.

## 성분에디터가 미국에서 팔리는 곳 (확인한 것)

- Target: 2026-09-10부터 Target Beauty Studio에 입점(성분에디터·밀크터치 공동 보도자료). 그 전부터 콜라겐 마스크 8종이 전국 매장에 있었다. 상품 페이지 예: [딥 콜라겐 오버나이트 마스크](https://www.target.com/p/sungboon-editor-deep-collagen-overnight-facial-mask-niacin-vita-c/-/A-94419117).
- Ulta: 딥 콜라겐 마스크 라인이 "Only at Ulta"로 판매. 예: [Deep Collagen Niacin Vita C Brightening Mask](https://www.ulta.com/p/deep-collagen-niacin-vita-c-brightening-mask-pimprod2056638) 6매 $29.
- Amazon, TikTok Shop: 리포트상 주요 채널. 한국 공식몰은 딥 콜라겐 마스크를 "[아마존 1위]"로 표시하지만 순위 자체는 확인하지 못했다.

## 원천별 판단

| 원천 | 얻을 수 있는 것 | 자동 수집 | 판단 |
|---|---|---|---|
| Target 상품·리뷰 페이지 | 가격, 평점, 리뷰 | robots.txt는 `/p/`를 막지 않지만 이용약관이 스크래핑·데이터 수집 도구·체계적 저장을 금지하고, 승인되지 않은 에이전트의 접근을 명시적으로 금지 | **미연결**. Target 서면 허가 없이는 수집하지 않는다 |
| Ulta 상품·리뷰 페이지 | 가격, 평점, 리뷰 | 약관 페이지가 스크립트로 그려져 조항을 확인하지 못함 | **미연결**. 허용을 확인하기 전까지 수집하지 않는다 |
| Amazon Creators API (PA-API 5 후속, PA-API는 2026-05-15 종료) | 상품 목록·가격·평점 필터 | Associates 승인 계정과 최근 30일 적격 판매 10건 필요. 리뷰 본문 기능은 찾지 못함 | **조건부**. 계정 요건을 갖추면 가격·평점 관측 후보 |
| Amazon SP-API Customer Feedback API | 리뷰·반품 기반 인사이트(상위 불만 주제 등) | 판매자 계정 승인 필요(US·UK·JP 제공) | **회사 승인 원천**. 올리브인터내셔널 판매자 계정으로만 가능 |
| TikTok Shop Partner API | 주문·상품·리뷰 | 판매자 인가 필요 | **회사 승인 원천** |
| Reddit Data API | 커뮤니티 언급 | 2025-11부터 새 클라이언트는 승인 필요, 상업 이용은 별도 계약 | **보류**. 공식 문서로 현재 조건을 다시 확인한 뒤 검토 |
| YouTube Data API | 영상 댓글 | 키는 있음 | **정책 확인 전 비활성**(결정 기록 참고) |
| GDELT 국가별 기사 | 브랜드 기사 수(매체 소재국) | 공개 API, 무인증 | **연결됨**. 429가 잦아 실패 시 이전값 유지·실패 표시 |
| Wikimedia 성분 문서 조회 | 영어권 성분 정보 탐색 | 공개 API | **연결됨**. 수요가 아니라 보조 지표 |
| 승인 파일 업로드(CSV/JSON) | 어떤 채널이든 리뷰 | 사람이 직접 올림, 브라우저 메모리에서만 처리 | **연결됨**. 모델 검증 전용 |

## 그래서 지금 할 수 있는 것

1. 미국 채널 데이터는 화면에 "미연결 · 승인 필요"로 남긴다(핵심 시장 탭, 고객 리뷰 탭 승인 채널 카드).
2. 회사 데이터를 받을 수 있게 되면 바로 붙일 수 있도록 입력 형식은 이미 있다: 리뷰 파일 업로드(`market, channel, product, review_date, text` 필수).
3. 경쟁 비교는 한국 공식몰(아누아·메디큐브·토리든)로 매일 하고, 미국 경쟁 후보(메디큐브·바이오던스·아누아)는 같은 용도·제형·가격대로 고른 목록만 두고 수치는 비워 둔다.
4. 면접·포트폴리오에서는 "미국은 데이터 권한이 병목이라 회사 판매자 계정 API(Amazon SP-API Customer Feedback, TikTok Shop Partner API)를 붙이는 것이 첫 과제"라고 설명한다. 실제 기업 내부 데이터에 접근한 것처럼 표현하지 않는다.

## 출처

- [Target 이용약관](https://www.target.com/c/terms-conditions/-/N-4sr7l), [Target robots.txt](https://www.target.com/robots.txt), [Ulta robots.txt](https://www.ulta.com/robots.txt) (2026-12-10 확인)
- [Amazon Creators API](https://affiliate-program.amazon.com/creatorsapi/docs/en-us/introduction), [PA-API 5 종료 안내](https://affiliate-program.amazon.com/creatorsapi/docs/en-us/paapiv5-deprecation)
- [SP-API Customer Feedback API](https://developer-docs.amazon.com/sp-api/changelog/new-introducing-the-customer-feedback-api-v2024-06-01)
- [Target Beauty Studio 입점 보도](https://www.webull.com/news/15576790547579904)
- Reddit 조건은 2차 자료([Data365](https://data365.co/blog/reddit-api-pricing))만 확인했다. 공식 문서로 다시 확인할 것.
