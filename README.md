# investment-research-agent

## 실행

프로젝트 루트에서 아래 명령으로 API 키를 저장할 파일을 준비합니다. 기존 `.env`가 있으면 [예시 파일](.env.example)과 비교해 빠진 항목만 추가합니다. 두 API 키는 `.env`에 입력합니다. 모델 ID와 로컬 DB 주소는 [app/settings.yaml](app/settings.yaml)에서 관리합니다.

```sh
cp -n .env.example .env
```

### Docker로 전체 실행

처음 실행할 때 MySQL과 API를 함께 시작합니다. Compose는 루트의 `.env`를 자동으로 읽습니다.

```sh
docker compose up -d --build
```

### Docker에서 API만 다시 빌드하고 실행

MySQL(`db`)이 실행 중이고 진행 중인 분석이 끝났을 때 다음 명령을 사용합니다. `--no-deps`는 재빌드와 실행 대상을 `api`로 제한합니다.

```sh
docker compose up -d --build --no-deps api
docker compose logs -f api
```

모델 ID를 변경하면 다음 시장 분석 요청부터 적용됩니다. `.env`의 API 키를 변경하면 `docker compose up -d --no-deps --force-recreate api`로 API 컨테이너에 새 설정을 적용합니다.

### 로컬에서 FastAPI 실행

Python 3.12 이상과 Docker Compose를 사용합니다. MySQL만 Docker로 실행하고 FastAPI와 Alembic은 로컬 가상환경에서 실행합니다. 동일한 DB를 사용하는 API가 두 개 뜨지 않도록 기존 분석이 완료된 후 Docker의 API를 중지합니다.

```sh
docker compose stop api
docker compose up -d --wait db

python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test]'

unset DATABASE_URL
set -a
source .env
set +a
alembic upgrade head
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

의존성을 설치한 후에는 가상환경을 활성화한 상태에서 [run-local.sh](run-local.sh)로 DB 시작, 마이그레이션, API 실행을 한 번에 할 수 있습니다. Docker의 API도 중지하므로 진행 중인 분석이 끝난 후 실행합니다.

```sh
./run-local.sh
```

서버가 시작되면 브라우저에서 [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)로 접속해 Swagger UI를 사용할 수 있습니다. API 목록을 확인하고 **Try it out**으로 직접 호출합니다. 시장 분석을 제출하면 모델 호출 비용이 발생합니다. Docker로 전체를 실행한 경우에도 같은 주소를 사용하며, `API_PORT`를 지정했다면 그 포트로 접속합니다.

분석 결과는 `http://127.0.0.1:8000/analyses/{분석 ID}`에서 웹 페이지로 볼 수 있습니다. JSON은 `/v1/analyses/{분석 ID}`를 사용합니다. 템플릿은 [app/web/templates](app/web/templates)에 있으며 요청할 때마다 HTML을 만들므로 템플릿 수정은 과거 보고서에도 적용됩니다. 웹 페이지를 위해 `jinja2` 의존성이 추가되었으므로, 기존 가상환경은 `python -m pip install -e '.[test]'`를, Docker는 `docker compose up -d --build`를 다시 실행합니다.

[Compose 설정](docker-compose.yml)은 MySQL을 `127.0.0.1:13306`에 연결합니다. Docker의 API는 내부 주소 `db:3306`을 사용하고 로컬 API와 Alembic은 `app/settings.yaml`의 `database_url`을 사용합니다. 포트가 겹치면 `docker-compose.yml`의 호스트 포트와 `app/settings.yaml`의 `database_url` 포트를 함께 변경한 후 위 DB 시작 명령을 다시 실행합니다. 기존 MySQL 볼륨을 이어서 사용하며 포트 설정이 바뀌면 DB 컨테이너가 재생성될 수 있습니다.

새 터미널에서는 `source .venv/bin/activate`부터 실행합니다. 의존성 설치는 처음이나 의존성이 변경됐을 때 필요합니다. `.env`에는 셸에서 읽을 수 있는 `KEY=value` 형식을 사용하고 특수문자가 들어간 키는 작은따옴표로 감쌉니다. 로컬 API를 종료하려면 `Ctrl+C`를 누르고, Docker 실행으로 돌아갈 때는 `docker compose up -d --build`를 사용합니다.

#### 시작할 때 MySQL 연결이 거부되는 경우

`Can't connect to MySQL server on '127.0.0.1' ([Errno 61] Connection refused)`와 함께 `Application startup failed`가 나오면 DB가 `127.0.0.1:13306`에 열려 있지 않은 것입니다. 먼저 상태를 확인합니다.

```sh
docker compose ps -a db
```

`PORTS`에 `127.0.0.1:13306->3306/tcp`가 없으면 다음 명령으로 DB 컨테이너에 현재 설정을 적용한 후 API를 다시 실행합니다. 컨테이너가 새로 만들어질 수 있지만 `mysql-data` 볼륨의 데이터는 유지됩니다.

```sh
docker compose stop api
docker compose up -d --wait db
```

컨테이너 목록이 비어 있거나 중지 상태일 때도 같은 명령을 사용합니다. Docker 자체가 꺼져 있으면 Docker를 먼저 실행합니다.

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

실행 중에는 `queued` 또는 `running`으로 조회되며, 완료 후에는 `succeeded`와 분석 보고서를 반환합니다. 종목 분석은 시세 DB의 일봉을 사용하며 모델을 호출하지 않습니다.

완료 결과의 `workflow_node`는 `market_analysis` 또는 `stock_analysis`입니다. 노드 실행에 실패하면 `error`가 `analysis_failed`로 표시됩니다. API 시작 시 남아 있는 `queued` 및 `running` 작업은 `failed`와 `analysis_interrupted`로 기록되며, 분석이 필요하면 다시 제출할 수 있습니다.

종목 보고서의 `result.latest`는 기준일 이하의 마지막 일봉이고 `result.history`는 그로부터 1M, 3M, 6M, 9M, 12M 전(휴장일이면 직전 거래일)의 일봉입니다. 상장 이력이 짧으면 가장 이른 일봉을 넣고 `truncated`를 `true`로 표시합니다. `change_pct`는 해당 일봉 종가 대비 최신 종가의 등락률입니다. 시세 DB에 없는 종목은 `422`, DB에 접속할 수 없으면 `503`을 반환합니다. 최신 일봉의 날짜는 `result.trading_date`에서 확인합니다.

전체 API 목록과 단계별 계약은 [API 명세](docs/api.md)와 [구현 계획](plan.md)을 참고합니다.

## 시세 DB

종목 분석과 시장 분석의 일봉은 별도 MySQL(`trading_db`, 3306)에서 읽습니다. 이 서비스는 조회만 하며 스키마와 적재는 해당 DB를 관리하는 프로젝트가 담당합니다. `.env`에 [.env.example](.env.example) 형식으로 접속 주소를 지정합니다.

| 환경변수 | 용도 |
| --- | --- |
| `MARKET_DATABASE_URL` | 로컬에서 실행한 API가 접속하는 주소 |
| `MARKET_DATABASE_DOCKER_URL` | Docker의 API가 접속하는 주소. 호스트는 `host.docker.internal` |

- `ts`는 UTC로 저장된 일봉 시작 시각이며, 가장 가까운 0시의 날짜를 거래일로 읽습니다. 거래일 0시 UTC와 현지 0시를 UTC로 바꾼 값을 모두 처리합니다. 장 마감 시각을 `ts`로 저장하는 방식은 지원하지 않습니다.
- 시세 DB에는 쓰지 않으며 연결을 읽기 전용 세션으로 엽니다. 일봉은 `interval_dim.code='1d'`이고 `is_final=1`인 행만 사용합니다.
- 시장 분석은 심볼별로 필요한 21거래일이 DB에 모두 있을 때 DB를 사용하고, 그렇지 않으면 그 심볼 전체를 Yahoo Finance에서 조회합니다. 보고서의 `searches[].dataset`(`Market DB daily` 또는 `Yahoo Finance chart`)에서 출처를 확인합니다.
- 5분봉은 `SPY`, `QQQ`, KOSPI(`^KS11`), 코스닥(`^KQ11`)만 사용하며 Yahoo Finance에서 조회합니다. 나머지 자료는 일봉을 사용합니다.
- 한국 종목은 `.KS`·`.KQ` 접미사를 뺀 코드로 DB를 조회합니다.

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

## 시장 분석

[.env.example](.env.example)을 참고해 루트 `.env`에 `OPENAI_API_KEY`와 `ANTHROPIC_API_KEY`를 입력합니다. Docker와 로컬 API는 [app/settings.yaml](app/settings.yaml)의 모델 ID를 함께 사용합니다.

| YAML 설정 | 용도 |
| --- | --- |
| `models.low` | 가격 판정용 OpenAI 모델 |
| `models.medium` | 세 분석가와 최종 평가용 OpenAI 모델. Responses API의 웹 검색 지원이 필요합니다. |
| `models.high` | 최종 평가용 고성능 OpenAI 모델 |
| `models.counter` | 반론 전용 Claude 모델. 조직에서 웹 검색을 활성화하고 웹 검색을 지원하는 모델을 사용합니다. |

OpenAI 모델 세 개는 서로 다른 ID를 지정하고 Chat Completions의 JSON 객체 출력을 지원하는 모델을 사용합니다.

의존성 변경 시 `docker compose up -d --build --no-deps api`로 API 이미지를 갱신합니다. 시작 시 Alembic 0004가 최종 평가 모델 선택을 저장할 JSON 열을 추가합니다. 로컬 실행에서는 `python -m pip install -e '.[test]'` 후 `alembic upgrade head`를 실행합니다.

시장 분석은 미국 SPY·QQQ 또는 한국 KOSPI·코스닥 종합지수를 한 보고서에서 비교합니다. 심볼별 가격 판정은 `result.benchmarks`에서 조회합니다. 시장 분석 한 건이 정상 완료되면 **OpenAI 5회, Anthropic 1회**를 호출합니다. 각 모델 호출은 자동 재시도 없이 실행합니다. 분석가 3명과 반론 모델은 요청 안에서 직접 검색어와 웹 출처를 선택합니다. 별도 검색용 키 없이 두 모델 공급자의 내장 검색을 사용하며 도구 사용료가 추가될 수 있습니다. 가격 자료의 출처는 [시세 DB](#시세-db)를 참고합니다.

`result.searches`에서 검색 목적·실제 검색어와 결과 URL을 확인하고, 채택한 근거 ID로 `result.sources`의 원문과 요약을 조회합니다. [웹 근거 채택 기준](docs/api.md#웹-검색과-근거-조회)을 참고하세요.

 다음 명령으로 분석을 제출하고 진행 상태를 확인합니다.

```sh
curl -X POST http://localhost:8000/v1/analyses/market -H 'Content-Type: application/json' -d '{"market":"US"}'
curl "http://localhost:8000/v1/analyses/$ANALYSIS_ID"
curl 'http://localhost:8000/v1/market/latest?market=US'
```

단위·통합 테스트는 외부 HTTP 전송만 테스트에서 대체합니다. MySQL 검증은 임시 스키마 생성·삭제 권한이 있는 테스트 전용 `TEST_MYSQL_URL`을 설정합니다. 실호출 검증은 `RUN_LIVE_MARKET=1`을 명시한 경우에만 실행합니다. `tests/live`는 미국 1건, `tests/e2e`는 `TEST_API_URL`의 실행 중인 API에 미국·한국 각 1건을 제출합니다. 테스트별로 비용이 발생합니다.
