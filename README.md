# K-Beauty Insight | 포트폴리오 소스

성분에디터의 미국·한국 핵심 시장과 영국 성장 시장에 집중하여 공개 신호를 갱신하고, AI 분석을 검증한 뒤 사람이 판단하는 개인 AX 프로젝트.
공식 브랜드 서비스 또는 기업의 내부 시스템이 아닙니다.

**[대시보드 데모](https://lgdl24.github.io/kbeauty-insight/)** · [프로젝트 설계 및 한계](docs/architecture.md)

**[시장 전략 화면](https://lgdl24.github.io/kbeauty-insight/market.html)** · **[리뷰 직접 입력](https://lgdl24.github.io/kbeauty-insight/reviews.html#import)** · [시장 선정 및 구현 근거](docs/AX_V2_MARKET.md)

2025년 회사 제공 자료를 인용한 2026년 증권사 리포트상 국내 약 42%, 미국 약 40%입니다. 이 비중은 최신 실적이 아니라 시장 선택의 근거입니다. 공개 API의 일일 신호는 실제 매출이나 고객 리뷰를 대체하지 않습니다. CSV/JSON 리뷰는 모델 평가로만 분리합니다.

운영판은 성분에디터 한국 공식몰(sungboon.com) 상품 10개의 가격·재고·평점과 리뷰 게시판 첫 페이지를 robots.txt 허용 범위에서 매일 모으고, 아누아·메디큐브·토리든 공식몰과 비교합니다. 미국 채널(Amazon, TikTok Shop, Target, Ulta)은 허용된 자동 수집 원천이 없어 미연결로 표시합니다. 검토 근거는 [미국 데이터 원천 검토](docs/US_SOURCES.md)에 있습니다.

## 문제 정의

시장·고객 반응을 매번 수작업으로 비교하는 대신, 신뢰할 수 있는 데이터와 변화 기준을 고정하고 주간 브리핑을 생성합니다. 숫자는 코드가 계산하고, AI는 근거를 바탕으로 설명하며, 최종 판단은 사람이 내립니다.

## 핵심 구현

| 영역 | 주요 코드 | 검증 방식 |
|---|---|---|
| 성분에디터 시장 갱신 | `pipeline/strategy_market.py` | 공개 API, 실패 상태와 정상값 보존, 충분한 데이터가 있을 때만 변화 계산 |
| 리뷰 직접 입력 | `examples/review-import.js`, `pipeline/import_reviews.py` | CSV/JSON 스키마, 비식별 확인, 중복 방지, 라벨 기반 평가 |
| 수집 및 증분 병합 | `pipeline/sources.py`, `pipeline/pipeline.py` | 복합 키 중복 방지, 실패 원천의 마지막 정상 값 보존 |
| 데이터 모델링 | `pipeline/models/`, `pipeline/sql_tests/` | DuckDB + dbt, 일별 가격·성분 관심·판매처 지표의 키·수치 검증 |
| 리뷰 분석 에이전트 | `pipeline/review_agent.py`, `review_rules.py` | JSON 스키마, 근거 인용 일치, 별점과 감성 충돌 검토 |
| 모델 평가 | `pipeline/review_eval.py`, `review_insights.py` | 고정 표본, 도입 기준, 비용 및 재실행 일치도 |
| 주간 브리핑 | `pipeline/briefing.py` | 계산값 이외의 숫자 차단, 실패 시 템플릿 대체, 사람 판단 기록 |
| YouTube 연결 | `pipeline/youtube_comments.py` | 공식 API 연동 구조, 합성 응답 테스트, 정책 승인 전 실제 호출 차단 |

## 실행

Python 3.13, Node 22 권장. 아래 명령은 실제 수집이나 유료 모델 없이 실행됩니다.

```bash
python3 pipeline/tests.py
python3 pipeline/test_strategy.py
node --test examples/review-import.test.mjs
python3 examples/offline_demo.py
```

데모는 실제 관측값이 아닌 합성 시나리오로 중복 처리, 장애 복구와 브리핑을 확인합니다.
dbt 모델과 SQL 검사 정의도 포함되지만 공개판의 오프라인 단위 테스트는 dbt 실행 자체를 포함하지 않습니다.
별도 승인 데이터를 사용해 dbt를 실행하려면 `pipeline/requirements.txt` 의존성이 필요합니다.

공개 저장소는 독립적인 테스트 가능 소스입니다. `examples/strategy-ui.js`는 배포 대시보드의 브라우저 코드 검토용이며 운영 서버 전체는 포함되지 않습니다. 공개 Pages 입력 기능은 브라우저 안에서만 처리하고, 운영판의 승인된 LLM 검증은 별도 로컬 서버를 사용합니다.

## 공개 범위와 데이터 원칙

- 원본 운영 저장소와 분리한 소스 중심 공개판입니다. 비공개 저장소의 커밋 이력, 실제 수집 데이터, 리뷰 원문, 운영 DB, 로그, 인증 정보는 포함하지 않습니다.
- 테스트에 포함된 HTML과 리뷰는 동작 검증을 위한 모의 입력입니다. 실제 매장·상품명을 사용한 테스트도 관측 증거로 해석하지 않습니다.
- 공식몰 수집과 API 호출은 운영자의 이용약관·권한 확인을 전제로 합니다. 공개판 CLI에서 라이브 수집은 기본 비활성화되어 있으며, YouTube 실수집은 별도 정책 승인 확인 후에만 활성화할 수 있습니다.
- 모델 평가의 원본 데이터는 라이선스를 확인한 사용자만 별도로 준비할 수 있습니다. 실제 운영 대시보드의 결과는 이 저장소의 합성 테스트 결과와 구별됩니다.

제작: 이규동
