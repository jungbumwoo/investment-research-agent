# investment-research-agent

## 1단계 실행

프로젝트 루트에서 처음 실행할 때 이미지를 빌드하고 컨테이너를 생성합니다.

```sh
docker compose up --build -d
```

기존 환경에서 MySQL이 실행 중이라면 `docker compose up -d --no-deps api`로 API에 소스 마운트를 한 번 적용합니다. 이때 API 컨테이너가 교체됩니다.

### 기존 컨테이너 재사용

| 상황 | 명령 |
| --- | --- |
| 컨테이너를 유지한 채 중지 | `docker compose stop` |
| 중지한 컨테이너 다시 시작 | `docker compose start` |
| 실행 중에 `app/` 또는 `migrations/` 변경 반영 | `docker compose restart api` |
| Python 의존성 또는 Dockerfile 변경 반영 | `docker compose up -d --build --no-deps api` |

API는 로컬 `app/`과 `migrations/`를 직접 읽고 시작할 때마다 Alembic 마이그레이션을 적용합니다. API를 재시작하면 진행 중인 분석이 중단되므로 완료 후 재시작하세요.

MySQL은 `mysql-data` 볼륨을 `/var/lib/mysql`에 연결합니다. 같은 Compose 프로젝트에서 `docker compose down` 후 `docker compose up -d`를 실행하면 컨테이너를 새로 만들고 기존 볼륨을 다시 연결합니다. **`docker compose down -v`는 DB 볼륨까지 삭제합니다.**

### 분석 제출과 조회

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

실행 중에는 `queued` 또는 `running`으로 조회되며, 완료 후에는 `succeeded`와 샘플 보고서를 반환합니다.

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

## 2A 시장 분석

LangChain 의존성이 추가되어 최초 적용 시 `docker compose up -d --build`로 이미지를 갱신합니다. 기본값 `LLM_PROVIDER=fixed`는 키 없이 가상 자료와 노드별 고정 응답을 사용합니다.

```sh
curl -X POST http://localhost:8000/v1/analyses/market \
  -H 'Content-Type: application/json' -d '{"market":"US"}'
# 제출 응답의 id로 succeeded 상태를 확인한 뒤 조회합니다.
curl 'http://localhost:8000/v1/market/latest?market=US'
curl 'http://localhost:8000/v1/sectors/rankings?market=US'
```

MySQL 통합 테스트는 임시 스키마 생성·삭제 권한이 있는 테스트 전용 접속 URL을 `TEST_MYSQL_URL`에 설정하고 `python -m pytest tests/integration`으로 실행합니다. HTTP 테스트는 기본 고정 모델로 실행 중인 별도 Compose 환경에 미국·한국 분석을 한 건씩 생성합니다.

```sh
TEST_API_URL=http://localhost:8000 python -m pytest tests/e2e
```

### OpenAI 실호출 검증

가상환경에 `OPENAI_API_KEY`를 환경변수로 주입한 뒤 아래 명령을 한 번 실행합니다. 미국 샘플 한 건에 `gpt-4.1-mini`를 노드별 1회씩 최대 3회 호출합니다. 재시도는 0회이며 별도 비용·출력 토큰 한도를 두지 않습니다.

```sh
RUN_LIVE_MARKET=1 python -m pytest tests/live
```

API에서도 실호출하려면 Compose가 읽는 환경에 `LLM_PROVIDER=openai`, `LLM_MODEL=gpt-4.1-mini`, `OPENAI_API_KEY`를 설정하고 `docker compose up -d api`를 실행합니다. 이 설정에서는 시장 분석 제출마다 세 노드에서 과금이 발생할 수 있습니다.
