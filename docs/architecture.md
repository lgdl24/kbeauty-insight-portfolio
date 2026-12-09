# 설계와 검증

## 데이터 처리 흐름

```text
공개 원천 / 승인 데이터
    -> 정규화된 관측 레코드
    -> 키 기반 병합 및 실패 원천 이력 보존
    -> DuckDB + dbt 모델 / 품질 검사
    -> 검증 성공 시 집계 발행
    -> 주간 변화 감지 / AI 문장 검증
    -> 사람의 승인·보류·반려
```

리뷰 분석은 원문을 내부에서만 처리하고 감성·주제 집계를 별도로 생성하는 방식이다.
AI의 인용을 원문과 대조하고 별점과 충돌하는 결과는 사람 검토 대상으로 남긴다.
모델 선택은 정확도, 커버리지, 근거 일치, 반대 방향 오류, 안정성, 비용을 비교한다.
주제 정확도는 사람 정답이 없어 모델 간 일치도로만 평가한다.

## 검증 시나리오

- 동일 관측 반복 입력: 중복 발생 금지
- 수집 실패: 기존 관측 유지
- 원천 마크업 변경 및 잘못된 상품 ID: 실패 처리
- 정가 미표시: 할인율 NULL (0%로 가정하지 않음)
- 모델이 원문에 없는 인용을 출력: 폐기
- 모델이 계산값에 없는 숫자를 출력: 검증 실패, 템플릿 문장 대체
- 반려된 제안: 사유를 후속 브리핑에 전달
- YouTube 정책 확인 전: 실제 호출 차단, 모의 API로 테스트

## 원천과 제한

- Wikimedia Analytics API: https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/ — 성분 문서 열람 수는 제품 판매량·구매 의도가 아니다.
- Open Beauty Facts: https://world.openbeautyfacts.org/data — ODbL 적용 데이터는 라이선스 및 출처 표시가 필요하다.
- Open Prices: https://github.com/openfoodfacts/open-prices/blob/main/docs/guides/data.md — 커버리지가 없으면 가격 0으로 해석하지 않는다.
- Happy Endpoint / Sephora US: https://huggingface.co/datasets/happyendpoint/sephora-us-product-reviews — 원본 미포함. 제공자 약관에 따라 집계 및 시각화만 공개.
- YouTube: https://developers.google.com/youtube/terms/derived-metrics-policy — 파생 지표 승인 및 개인정보처리방침 확인 전까지 실측 분석을 수행하지 않는다.
- 공식 쇼핑몰: robots.txt 허용과 재이용 권한은 구별한다. 자동 수집 및 재배포 조건을 운영자가 재확인해야 한다.

실제 내부 판매·광고·재고·정산 자료는 이 공개 코드에 연결하지 않았다. 실제 브랜드에 대한 운영 참여나 업무 관계를 주장하지 않는다.
