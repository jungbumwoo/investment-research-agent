# investment-research-agent

## 1단계 실행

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

완료 결과의 `workflow_node`는 `market_analysis` 또는 `stock_analysis`입니다. 노드 실행에 실패하면 `error`가 `sample_analysis_failed`로 표시됩니다. API 시작 시 남아 있는 `queued` 및 `running` 작업은 `failed`와 `analysis_interrupted`로 기록되며, 분석이 필요하면 다시 제출할 수 있습니다.

고정 종목 샘플은 미국 AAPL과 한국 005930입니다. 두 샘플의 거래일은 2025-01-03이며, `as_of`를 생략하면 이 거래일을 사용합니다. 그보다 이른 날짜를 요청하면 `422`를 반환합니다.

전체 API 목록과 단계별 계약은 [API 명세](docs/api.md)와 [구현 계획](plan.md)을 참고합니다.

## 테스트 실행

프로젝트 루트에서 Python 3.12 이상으로 가상환경을 만들고 테스트 의존성을 설치합니다.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test]'
```

| 범위 | 실행 명령 |
| --- | --- |
| 전체 테스트 | `python -m pytest` |
| 단위 테스트 | `python -m pytest tests/units/` |
| 통합 테스트 | `python -m pytest tests/integration/` |

단위 테스트는 시장·종목 분석 노드를 직접 호출합니다. 통합 테스트는 FastAPI의 `TestClient`와 테스트마다 새로 마이그레이션한 임시 SQLite DB를 사용하므로 Docker 없이 실행할 수 있습니다. 공통 fixture는 [tests/conftest.py](tests/conftest.py)에 있습니다.
