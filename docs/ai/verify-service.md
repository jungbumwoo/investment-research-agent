# 서비스 동작 검증

## 실행 조건

사용자가 이번 작업에서 서비스 검증 실행을 명시적으로 요청한 경우에만 아래 절차를 수행한다. 요청 한 번당 한 번 실행한다. 코드 수정, 문서 편집, 커밋, 단순한 사용법 문의만으로는 검증을 시작하지 않는다.

> 요청 예시 — `docs/ai/verify-service.md`에 따라 서비스를 실행하고 검증해 주세요.

프로젝트 루트에서 실행하고 관찰한 결과를 보고한다.
기본 검증은 관심 종목과 종목 분석, 분석 결과 웹 페이지, 오류 응답을 확인한다. 시장 분석은 1건마다 유료 모델 6회를 호출한다. 두 시장에 대한 유료 검증을 요청받았으면 셸에서 `VERIFY_PAID_MARKETS=1`을 지정한다. 실제 모델 검증은 사용자가 별도로 요청하고 호출 범위를 지정했을 때 [README](../../README.md)의 실호출 절차를 따른다.

## 1. 격리된 환경 시작

Docker 데몬과 Compose, 프로젝트의 테스트 환경을 확인한다. Python 3.12 이상과 `python -m pip install -e '.[test]'`로 준비한 환경을 사용한다.
실행마다 고유한 프로젝트 이름을 만들고 이후 모든 Compose 명령에 같은 이름과 파일을 사용한다. 아래 명령은 한 셸에서 실행한다. 도구 호출마다 셸이 바뀌면 생성한 프로젝트 이름을 보관하고 각 명령에 다시 지정한다.

```sh
docker info --format '{{.ServerVersion}}'
docker compose version
export COMPOSE_PROJECT_NAME="ira-verify-$(python -c 'from uuid import uuid4; print(uuid4().hex)')"
export COMPOSE_FILE=docker-compose.yml
export API_PORT=0 RUN_LIVE_MARKET=0
if [ "${VERIFY_PAID_MARKETS:-0}" != 1 ]; then unset OPENAI_API_KEY ANTHROPIC_API_KEY; fi
echo "$COMPOSE_PROJECT_NAME"
docker compose --env-file /dev/null config --quiet
docker compose --env-file /dev/null up -d --build --wait --wait-timeout 150
docker compose --env-file /dev/null ps -a
docker compose --env-file /dev/null port api 8000
```

`db`가 healthy이고 `api`가 running인지 확인한다. API에는 별도 healthcheck가 없으므로 HTTP 준비를 따로 확인한다. 출력된 로컬 주소를 사용한다.

```sh
export TEST_API_URL="http://$(docker compose --env-file /dev/null port api 8000)"
curl --noproxy '*' --fail --silent --show-error --retry 15 --retry-delay 1 --retry-connrefused --max-time 3 --retry-max-time 30 "$TEST_API_URL/v1/watchlist"
```

## 2. 실제 요청과 결과 확인

1. [API 점검표](#api-점검표)에 따라 관심 종목, 종목 분석, 오류 응답을 직접 확인한다.
2. 두 시장의 실호출을 명시적으로 요청받고 시작 전에 README의 키와 모델 ID를 셸에 설정한 경우에만 `RUN_LIVE_MARKET=1 python -m pytest -q -rs tests/e2e/test_market_http.py`를 실행한다. US·KR 두 사례가 모두 통과했는지 확인한다. 환경변수 누락으로 건너뛴 테스트는 미검증으로 표시한다.
3. 완료된 분석 ID로 [웹 페이지](#분석-결과-웹-페이지)가 JSON 응답을 반영하는지 확인한다. 종목 분석은 항상 확인하고, 시장 분석은 2번을 실행한 경우 시장별로 확인한다.
4. E2E가 완료되면 [점검표](#api-점검표)의 시장 보고서와 출처를 확인한다. E2E 테스트는 제출 ID를 대조하고 점검표에서는 최신 조회로 확인한 ID를 보고한다.

## 3. 실패 진단과 정리

실패하면 해당 단계에서 응답 코드, 분석 ID, 오류 코드와 아래 명령의 관련 로그를 확인한다. 키, 비밀번호, 접속 문자열은 출력에 포함하지 않는다. 요청이 시간 초과되면 기존 ID로 상태를 확인한다. 중복 제출을 피한다.

```sh
docker compose --env-file /dev/null ps -a
docker compose --env-file /dev/null logs --no-color --tail 80 api db
```

성공·실패 모두 이번 실행에서 직접 생성한 `ira-verify-*` 프로젝트 이름을 확인한 뒤 그 프로젝트만 정리한다. 프로젝트 이름이 유실되면 최초 출력에서 복구한다. 사용자가 지정한 기존 환경을 점검할 때는 해당 환경의 생명주기와 데이터를 보존한다.

```sh
case "${COMPOSE_PROJECT_NAME:?}" in
  ira-verify-*) docker compose --env-file /dev/null -p "$COMPOSE_PROJECT_NAME" down --volumes --rmi local ;;
  *) echo "검증 프로젝트 이름을 확인하세요" >&2; exit 1 ;;
esac
```

최종 답변에는 각 단계의 통과·실패·미검증 여부, 시장별 분석 ID, 종목 분석 상태, 웹 페이지 확인 결과, 오류 응답 코드, 정리 결과를 적는다. 실패 시 기대값과 관찰값을 함께 적는다. 실제로 관찰한 범위 안에서 서비스 상태를 판정한다.

## API 점검표

종목 노드는 [시세 DB](../../README.md#시세-db)의 일봉을 사용하고 시장 노드는 시세 DB와 외부 공급자를 조회한다. 격리된 환경에서 종목 분석을 확인하려면 1단계 전에 `MARKET_DATABASE_DOCKER_URL`을 셸에 지정한다. 지정할 수 없으면 종목 분석 제출이 503인지 확인하고 종목 분석과 그 웹 페이지는 미검증으로 표시한다. 프로젝트 루트에서 1단계에서 설정한 `TEST_API_URL`을 사용한다. HTTP 상태와 응답 본문을 모두 확인한다.

### 관심 종목과 종목 분석

```sh
curl -si "$TEST_API_URL/v1/watchlist"
curl -si "$TEST_API_URL/v1/analyses/stocks/005930" -H 'Content-Type: application/json' -d '{"market":"KR"}'
```

- 관심 종목은 200이며 `US/AAPL`과 `KR/005930`을 포함한다.
- 제출은 202이며 응답의 `id`는 UUID다. 아래 명령에 해당 ID를 넣어 0.5초 간격으로 최대 30회 조회한다. 완료 즉시 조회를 끝낸다.

```sh
curl -si "$TEST_API_URL/v1/analyses/$ANALYSIS_ID"
```

- 조회는 200이어야 한다. `queued`와 `running`이면 계속 조회하고 `failed`이면 `error`를 보고한다. 제한 시간까지 완료되지 않으면 시간 초과로 처리한다.
- `succeeded`이면 제출 ID 일치, `error=null`, `kind=stock`, `market=KR`, `symbol="005930"`, `result.workflow_node=stock_analysis`, `result.currency=KRW`, 비어 있지 않은 `result.summary`, `result.latest`를 확인한다. `result.history`는 `1M`, `3M`, `6M`, `9M`, `12M` 순서의 5개 항목이다.

### 분석 결과 웹 페이지

`GET /analyses/{id}`는 `/v1/analyses/{id}`의 JSON을 HTML로 보여준다. `succeeded` 상태인 `ANALYSIS_ID`를 지정하고 두 응답을 비교한다. 종목 분석과 시장 분석에 각각 실행한다.

```sh
ANALYSIS_ID="$ANALYSIS_ID" python - <<'EOF'
import html, os, re
import httpx

base, uid = os.environ["TEST_API_URL"], os.environ["ANALYSIS_ID"]
with httpx.Client(base_url=base, trust_env=False) as client:
    detail = client.get(f"/v1/analyses/{uid}").json()
    response = client.get(f"/analyses/{uid}")
    css = client.get("/static/report.css")

page = response.text
# 태그를 제거한 화면 글자와 비교한다. 마크다운 링크는 화면에서 이름만 남는다.
text = html.unescape(re.sub(r"<[^>]+>", "", page))
plain = lambda value: re.sub(r"\[([^\]]*)\]\(https?://(?:[^\s()]|\([^\s()]*\))+\)", r"\1", value)

result = detail["result"]
expected = [detail["id"], detail["market"], detail["as_of"], result["trading_date"], result["currency"]]
if result["workflow_node"] == "stock_analysis":
    expected += [result["symbol"], result["summary"], result["latest"]["date"]]
    expected += [value for item in result["history"] for value in (item["period"] + " 전", item["candle"]["date"])]
else:
    evaluation = result["evaluation"]
    expected += [result["summary"], evaluation["uncertainty"]]
    expected += [h[k] for h in result["hypotheses"].values() for k in ("summary", "observation", "limitation")]
    expected += [c[k] for c in result["counterarguments"] for k in ("alternative", "impact", "opinion")]
    expected += [v[k] for v in evaluation["verdicts"] for k in ("decision", "reason")]
    expected += [value for symbol, b in result["benchmarks"].items() for value in (symbol, b["name"])]
    expected += [row["sector"] for row in result["findings"]["inputs"]["prices"]]
    expected += [run["actual_id"] for run in result["model_runs"]]
    expected += [f'출처 ({len(result["sources"])})', f'검색 기록 ({len(result["searches"])})']

missing = [value for value in expected if plain(value) not in text]
missing += [f"source-{key}" for key in result["sources"] if f'id="source-{key}"' not in page] \
    if result["workflow_node"] == "market_analysis" else []
print("page", response.status_code, response.headers["content-type"])
print("css", css.status_code)
print("checked", len(expected), "missing", len(missing))
for value in missing:
    print("  -", value[:120])
assert response.status_code == css.status_code == 200 and not missing
EOF
```

- 페이지는 200 `text/html`, 스타일시트는 200이며 `missing`은 0이다.
- 시장 분석 페이지는 브라우저에서도 연다. 섹터·매크로·심리 순서, `SPY`나 KOSPI(`^KS11`)가 먼저 나오는 순서, 근거 ID를 눌렀을 때 출처로 이동하는지, 좁은 화면에서 잘리는 내용이 없는지 확인한다. 브라우저를 쓸 수 없으면 미검증으로 표시한다.
- 위 스크립트는 글자가 있는지만 확인한다. 값이 올바른 위치에 있는지와 가격·수익률의 표시 형식은 브라우저에서 확인한다.

### 잘못된 입력과 없는 리소스

```sh
curl -si "$TEST_API_URL/v1/analyses/stocks/005930" -H 'Content-Type: application/json' -d '{"market":"US"}'
curl -si "$TEST_API_URL/v1/analyses/00000000-0000-0000-0000-000000000000"
curl -si "$TEST_API_URL/analyses/00000000-0000-0000-0000-000000000000"
```

시장·심볼이 불일치하면 422, 존재하지 않는 분석 ID는 404를 기대한다. 웹 페이지의 404는 `text/html`이다.

### 시장 분석

E2E 테스트가 제출한 시장별 분석을 아래 명령으로 조회한다. 시장별로 `US`, `KR`을 각각 대입한다.

```sh
curl -si "$TEST_API_URL/v1/market/latest?market=$MARKET"
```

- 응답은 200이고 `market`은 요청한 시장과 동일하다.
- `result.workflow_node`는 `market_analysis`다. `result.findings`의 `sector`, `macro`, `sentiment`는 각각 요약이 있고 해당 `source_id`가 `inputs.source_ids`의 같은 항목과 일치한다.

API 계약은 [API 명세](../api.md), 자료는 [시세 DB 조회](../../app/providers/market_db.py)와 [시장 자료](../../app/providers/market_data.py)를 기준으로 관리한다. 엔드포인트나 자료 출처 변경 시 이 점검표와 [HTTP 테스트](../../tests/e2e/test_market_http.py)를 함께 확인한다. 보고서 필드를 바꾸면 [웹 템플릿](../../app/web/templates)과 [웹 테스트](../../tests/integration/test_web.py), 위 비교 스크립트도 확인한다.
