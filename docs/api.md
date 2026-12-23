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
