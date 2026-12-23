# investment-research-agent

## 1A 실행

```sh
docker compose up --build -d
```

API가 시작되면 분석을 제출합니다.

```sh
curl -X POST http://localhost:8000/v1/analyses/stocks/005930 \
  -H 'Content-Type: application/json' -d '{"market":"KR"}'
```

제출 응답의 `id`를 사용해 결과를 조회합니다.

```sh
ANALYSIS_ID='제출 응답의 id'
curl "http://localhost:8000/v1/analyses/$ANALYSIS_ID"
curl http://localhost:8000/v1/watchlist
```

실행 중에는 `queued` 또는 `running`으로 조회되며, 완료 후에는 `succeeded`와 샘플 보고서를 반환합니다. Compose는 API가 시작할 때 Alembic 마이그레이션을 적용하고 MySQL 데이터를 이름 있는 볼륨에 저장합니다.

고정 종목 샘플은 미국 AAPL과 한국 005930입니다. 두 샘플의 거래일은 2025-01-03이며, `as_of`를 생략하면 이 거래일을 사용합니다. 그보다 이른 날짜를 요청하면 `422`를 반환합니다.

전체 API 목록과 단계별 계약은 [API 명세](docs/api.md)와 [구현 계획](plan.md)을 참고합니다.
