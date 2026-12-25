# API 명세

투자 리서치 서비스에서 구현할 `/v1` 엔드포인트 목록입니다.

| Method | Endpoint | 역할 |
| --- | --- | --- |
| `POST` | `/v1/analyses/market` | 시장 분석 실행 |
| `POST` | `/v1/analyses/stocks/{symbol}` | 종목 분석 실행 |
| `GET` | `/v1/analyses/{id}` | 분석 상태 및 결과 조회 |
| `GET` | `/v1/market/latest` | 최신 시장 분석 조회 |
| `GET` | `/v1/sectors/rankings` | 섹터 순위 조회 |
| `GET` | `/v1/stocks/{symbol}/latest-analysis` | 최신 종목 분석 조회 |
| `POST` | `/v1/watchlist` | 관심 종목 등록 |
| `GET` | `/v1/watchlist` | 관심 종목 조회 |

분석 요청의 `market`과 `as_of`, 분석 상태, 최신 결과 선정 기준은 [공통 계약](../plan.md#공통-계약)을 참고합니다. 관심 종목 등록의 요청·응답 형식은 추후 정의합니다.

라우터와 관련 모듈의 위치는 [프로젝트 구조](architecture.md)에서 확인할 수 있습니다.

## 시장 분석과 섹터 순위

시장 분석 POST 본문의 `market`과 두 조회 API의 `market` 쿼리는 `US` 또는 `KR`입니다. 누락하거나 다른 값을 보내면 422를 반환합니다. 샘플 거래일은 미국 2025-01-02·03, 한국 2025-01-03·06입니다. 요청한 `as_of`까지의 가장 최근 샘플을 사용하며, 그 이전 자료가 없으면 422를 반환합니다.

- `GET /v1/market/latest?market=US`는 최신 분석의 상세 정보와 `result.findings`를 반환합니다. `inputs`에는 가상 가격·거시지표·뉴스와 출처 ID가, `sector`, `macro`, `sentiment`에는 해석과 출처 ID가 담깁니다.
- `GET /v1/sectors/rankings?market=US`는 같은 보고서의 `analysis_id`, `market`, `as_of`, `rankings`를 반환합니다. 두 요청 사이에 더 최신 결과가 완료될 수 있으므로 보고서와 순위를 결합할 때는 분석 ID를 확인합니다.

두 조회는 순위가 있는 성공 보고서 중 검증 실패를 제외하고 기준일, 완료 시각 순으로 최신 결과를 선택합니다. 해당 보고서가 없으면 404입니다. 이전 단계의 보고서는 ID로 조회할 수 있습니다.

점수는 5거래일 수익률(%)의 40%와 20거래일 수익률(%)의 60%를 합산합니다. 반올림 전 점수를 내림차순으로 비교하고 동점에는 공동 순위(1, 2, 2, 4)를 부여합니다. 응답 숫자는 소수점 둘째 자리까지 반올림합니다.
