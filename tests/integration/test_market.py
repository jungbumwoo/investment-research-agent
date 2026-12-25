from datetime import date
import json
from urllib.parse import unquote
from unittest.mock import Mock
from threading import Barrier, Event

import httpx
import pytest

from app.llm import market as llm
from app.main import app
from app.repositories.analysis import AnalysisRow

pytestmark = pytest.mark.usefixtures("market_http")


def submit(client, market="US", as_of=None):
    response = client.post("/v1/analyses/market", json={"market": market, "as_of": as_of})
    assert response.status_code == 202
    return client.get(f"/v1/analyses/{response.json()['id']}").json()


def latest(client, market="US"):
    return client.get("/v1/market/latest", params={"market": market}).json()


def test_empty_and_invalid_market(client):
    """첫 보고서가 없으면 404를, 시장 누락이나 잘못된 시장은 422를 반환한다."""
    # Given
    queries = [{"market": "US"}, {}, {"market": "UK"}]

    # When
    responses = [client.get("/v1/market/latest", params=query) for query in queries]

    # Then
    assert [response.status_code for response in responses] == [404, 422, 422]


def test_latest_is_market_specific_and_uses_as_of(client):
    """다른 시장이나 더 과거의 분석이 나중에 끝나도 시장별 최신 보고서가 유지된다."""
    # Given
    us = submit(client, as_of="2025-01-03")
    kr = submit(client, "KR", "2025-01-06")

    # When
    older = submit(client, "US", "2025-01-02")
    client.post("/v1/analyses/stocks/AAPL", json={"market": "US", "as_of": "2025-01-06"})

    # Then
    assert older["result"]["trading_date"] == "2025-01-02"
    assert us["as_of"] == "2025-01-03"
    assert kr["as_of"] == "2025-01-06"
    for report in (us, kr):
        market = report["market"]
        assert latest(client, market) == report


def test_latest_excludes_failed_verification(client):
    """같은 기준일에는 나중에 완료된 보고서를 선택하며 검증 실패 보고서는 제외한다."""
    # Given
    first = submit(client)
    second = submit(client)
    before = latest(client)

    # When
    with app.state.repository.sessions.begin() as session:
        session.get(AnalysisRow, second["id"]).verification_status = "failed"
    after = latest(client)

    # Then
    assert before == second
    assert after == first


@pytest.mark.parametrize("order", [("sector", "macro", "sentiment"), ("sentiment", "macro", "sector")])
def test_parallel_analysts(client, monkeypatch, order):
    """세 노드를 동시에 시작해 응답 순서를 바꿔도 각 출처와 해석이 한 번씩 보고서에 들어간다."""
    # Given
    barrier = Barrier(3, timeout=5)
    ready = {name: Event() for name in order}
    ready[order[0]].set()
    completed = []
    original = llm.market_model

    def ordered_model(node, model_id, prompt):
        if node not in order:
            return original(node, model_id, prompt)
        barrier.wait()
        assert ready[node].wait(5)
        message = original(node, model_id, prompt)
        completed.append(node)
        if len(completed) < len(order):
            ready[order[len(completed)]].set()
        return message

    monkeypatch.setattr(llm, "market_model", ordered_model)

    # When
    result = submit(client)["result"]

    # Then
    assert completed == list(order)
    findings = result["findings"]
    for node in order:
        assert findings[node]["source_id"] == findings["inputs"]["source_ids"][node]
        assert result["hypotheses"][node]["summary"] == findings[node]["summary"]


def test_invalid_model_response_preserves_previous_report(client, monkeypatch):
    """매크로 응답 형식이 잘못되면 실패 원인을 남기고 기존 최신 보고서를 보존한다."""
    # Given
    first = submit(client, as_of="2025-01-03")
    previous = latest(client)
    original = llm.market_model

    def malformed(node, model_id, prompt):
        if node == "macro":
            return '{"summary": null}', model_id
        return original(node, model_id, prompt)

    monkeypatch.setattr(llm, "market_model", malformed)

    # When
    failed = submit(client, as_of="2025-01-04")

    # Then
    assert failed["status"] == "failed"
    assert failed["error"] == "macro_invalid_response"
    assert failed["result"] is None
    assert latest(client) == first
    assert latest(client) == previous


def test_evaluation_selection_survives_failure(client, monkeypatch):
    """평가 요청 직전에 선택한 모델을 저장해 응답 실패 후에도 해당 ID에서 확인할 수 있다."""
    # Given
    original = llm.market_model
    selections = []

    def fail_final(node, model_id, prompt):
        if node == "evaluation":
            with app.state.repository.sessions() as session:
                row = session.query(AnalysisRow).filter_by(status="running").one()
                selections.append((row.execution_metadata, model_id))
            raise TimeoutError
        return original(node, model_id, prompt)

    monkeypatch.setattr(llm, "market_model", fail_final)

    # When
    failed = submit(client)
    with app.state.repository.sessions() as session:
        stored = session.get(AnalysisRow, failed["id"]).execution_metadata

    # Then
    assert failed["error"] == "evaluation_model_failed"
    assert failed["result"] is None
    assert selections == [(stored, stored["model_id"])]
    assert stored["tier"] in ("medium", "high")


def test_model_trace_and_sources(client):
    """ID로 다시 조회한 보고서에서 여섯 모델의 기록과 가설별 출처를 확인할 수 있다."""
    # Given
    detail = submit(client)

    # When
    report = client.get("/v1/analyses/" + detail["id"]).json()["result"]

    # Then
    assert [run["provider"] for run in report["model_runs"]] == ["openai"] * 4 + ["anthropic", "openai"]
    assert [run["tier"] for run in report["model_runs"][:4]] == ["low", "medium", "medium", "medium"]
    assert all(run["actual_id"] for run in report["model_runs"])
    assert all(key in report["sources"] for h in report["hypotheses"].values() for key in h["evidence"])
    assert report == detail["result"]
    assert latest(client) == detail


def test_missing_daily_stops_before_model(client, monkeypatch):
    """일봉 공급자가 실패하면 모델 호출 없이 분석이 실패하고 보고서를 저장하지 않는다."""
    # Given
    post = Mock()
    monkeypatch.setattr(httpx, "post", post)
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: httpx.Response(
        503, request=httpx.Request("GET", "https://example.org"),
    ))

    # When
    detail = submit(client)

    # Then
    assert detail["error"] == "price_missing_daily"
    assert detail["result"] is None
    post.assert_not_called()


def test_reuse_model_for_same_analysis(client):
    """동일한 실행 ID로 최종 평가에 다시 진입하면 두 번째 추첨을 건너뛴다."""
    # Given
    repository = app.state.repository
    uid = repository.create("market", "KR", None, date(2025, 1, 3))
    repository.claim(uid)
    selection = {"model_id": "gpt-test", "tier": "medium", "version": "test"}

    # When
    initial = repository.reserve_evaluation(uid, lambda: selection)
    repeated = repository.reserve_evaluation(uid, lambda: pytest.fail("unexpected second draw"))

    # Then
    assert initial == repeated == selection


def test_invalid_reference_blocks_publication(client, monkeypatch):
    """기사 검색 결과에 없는 출처를 인용한 분석은 반론 단계 전에 중단한다."""
    # Given
    original = llm.market_model
    nodes = []

    def unknown_id(node, model_id, prompt):
        nodes.append(node)
        content, actual = original(node, model_id, prompt)
        if node == "sentiment":
            msg = content["output"][-1]["content"][0]
            answer = json.loads(msg["text"])
            answer["analysis"]["evidence"] = ["unknown"]
            msg["text"] = json.dumps(answer)
        return content, actual

    monkeypatch.setattr(llm, "market_model", unknown_id)

    # When
    detail = submit(client)

    # Then
    assert detail["error"] == "sentiment_invalid_source"
    assert detail["result"] is None
    assert "counter" not in nodes
    assert "evaluation" not in nodes


def test_reject_inconsistent_classification(client, monkeypatch):
    """저성능 모델이 일봉 규칙과 다른 방향을 반환하면 유료 후속 노드를 호출하지 않는다."""
    # Given
    original = llm.market_model
    invoked = []

    def wrong_direction(node, model_id, prompt):
        invoked.append(node)
        content, actual = original(node, model_id, prompt)
        output = json.loads(content)
        output["benchmarks"]["QQQ"]["daily"] = "상승"
        return json.dumps(output), actual

    monkeypatch.setattr(llm, "market_model", wrong_direction)

    # When
    detail = submit(client)

    # Then
    assert detail["error"] == "price_rule_mismatch"
    assert invoked == ["price"]


@pytest.mark.parametrize("market,primary,secondary", [
    ("US", "SPY", "QQQ"),
    ("KR", "^KS11", "^KQ11"),
])
def test_joint_benchmarks(client, monkeypatch, market, primary, secondary):
    """두 기준의 등락이 다르면 한 보고서에 각 흐름과 섹터의 일간 상대수익률을 담아 여섯 번만 호출한다."""
    # Given
    original = llm.market_model
    calls = []

    def capture(node, model_id, prompt):
        data = json.loads(prompt.split("\n")[-1].split(": ", 1)[-1])
        calls.append((node, data))
        return original(node, model_id, prompt)

    monkeypatch.setattr(llm, "market_model", capture)

    # When
    detail = submit(client, market)

    # Then
    assert detail["status"] == "succeeded", detail["error"]
    report = detail["result"]
    assert len(calls) == 6
    assert all(set(data["benchmarks"]) == {primary, secondary} for _, data in calls)
    assert set(report["benchmarks"]) == {primary, secondary}
    first = report["benchmarks"][primary]["price_action"]
    second = report["benchmarks"][secondary]["price_action"]
    assert first["daily"] == "보합"
    assert second["daily"] == "하락"
    assert first["turning_at"] is None
    assert second["turning_at"] == second["segments"][0]["end"]
    assert len(first["segments"]) == 1
    assert len(second["segments"]) == 2
    assert first["rationale"] != second["rationale"]
    for row in report["findings"]["inputs"]["prices"]:
        assert row["relative_daily_pp"] == {primary: 0, secondary: pytest.approx(100 * 2 / 101)}
    assert not any("segment" in source["facts"] for source in report["sources"].values())


def test_intraday_bars_only_for_benchmarks(client, monkeypatch):
    """5분봉은 SPY, QQQ, KOSPI, KOSDAQ만 조회하고 나머지 자료는 일봉을 쓴다."""
    # Given
    original = httpx.get
    intraday = set()

    def record(url, *, params, **kwargs):
        if params["interval"] == "5m":
            intraday.add(unquote(url.rsplit("/", 1)[1]))
        return original(url, params=params, **kwargs)

    monkeypatch.setattr(httpx, "get", record)

    # When
    us, kr = submit(client, "US"), submit(client, "KR")

    # Then
    assert us["status"] == kr["status"] == "succeeded"
    assert intraday == {"SPY", "QQQ", "^KS11", "^KQ11"}
    for report, market_assets, macro, proxies in (
        (us, {"SPY", "GLD"}, {"^TNX", "^IRX", "DX-Y.NYB"}, set()),
        (kr, {"069500.KS", "132030.KS"}, {"KRW=X", "USDJPY=X"}, {"069500.KS", "229200.KS"}),
    ):
        facts = [source["facts"] for source in report["result"]["sources"].values()]
        assert {item["asset"] for item in facts if "asset" in item} == market_assets
        dated = [item for item in facts if item.get("basis") == "전 거래일 일봉"]
        assert {item["symbol"] for item in dated} == macro
        assert all(item["date"] < report["result"]["trading_date"] for item in dated)
        daily_turnover = {item["proxy_etf"] for item in facts if item.get("method") == "일봉 종가 × 거래량"}
        assert daily_turnover == proxies


def test_missing_secondary_intraday(client, monkeypatch):
    """코스닥 장중 시세가 비면 일간 분석과 코스피 장중 흐름을 보존하고 코스닥 구간은 생략한다."""
    # Given
    original = httpx.get

    def without_intraday(url, *, params, **kwargs):
        if url.endswith("KQ11") and params.get("interval") == "5m":
            return httpx.Response(404, request=httpx.Request("GET", url))
        return original(url, params=params, **kwargs)

    monkeypatch.setattr(httpx, "get", without_intraday)

    # When
    detail = submit(client, "KR")

    # Then
    assert detail["status"] == "succeeded", detail["error"]
    benchmarks = detail["result"]["benchmarks"]
    assert benchmarks["^KS11"]["price_action"]["pattern"] == "상승"
    action = benchmarks["^KQ11"]["price_action"]
    assert action["daily"] == "하락"
    assert action["pattern"] is None
    assert action["missing_reason"]
    assert action["segments"] == []


def test_secondary_daily_is_required(client, monkeypatch):
    """QQQ의 일봉이 없으면 분석을 중단하고 모델을 호출하지 않는다."""
    # Given
    original = httpx.get
    post = Mock()

    def missing_qqq(url, *, params, **kwargs):
        if url.endswith("/QQQ") and params["interval"] == "1d":
            return httpx.Response(404, request=httpx.Request("GET", url))
        return original(url, params=params, **kwargs)

    monkeypatch.setattr(httpx, "get", missing_qqq)
    monkeypatch.setattr(httpx, "post", post)

    # When
    detail = submit(client, "US")

    # Then
    assert detail["error"] == "price_missing_daily"
    assert detail["result"] is None
    post.assert_not_called()


def test_native_search_report(client, monkeypatch):
    """실제 도구 검색어, 채택 원문, 근거 요약과 반론 검색 이력이 분석 ID 재조회에서도 연결된다."""
    # Given
    from datetime import timedelta

    from app.llm import web_search

    original = llm.market_model
    article = "https://example.org/release"
    query = "예상과 달랐던 발표 시각"

    def cite_article(node, model_id, prompt):
        body, actual = original(node, model_id, prompt)
        if node == "macro":
            action = body["output"][0]["action"]
            action.update(queries=[query], sources=[{"url": article, "title": "발표 자료"}])
            message = body["output"][-1]["content"][0]
            answer = json.loads(message["text"])
            answer["citations"] = [{"url": article, "summary": "발표 직후 변동성 증가"}]
            answer["analysis"]["evidence"] = [article]
            message["text"] = json.dumps(answer)
        return body, actual

    monkeypatch.setattr(llm, "market_model", cite_article)
    monkeypatch.setattr(web_search, "publication_time", lambda url, close: (close - timedelta(hours=2), None))

    # When
    detail = submit(client)
    report = client.get("/v1/analyses/" + detail["id"]).json()["result"]

    # Then
    assert detail["status"] == "succeeded", detail["error"]
    assert report["call_counts"]["model"] == 6
    assert report["call_counts"]["web_search"] == 4
    web = {s["analyst"]: s for s in report["searches"] if s["action"] == "search"}
    assert set(web) == {"sector", "macro", "sentiment", "counter"}
    assert web["counter"]["query"] == "벤치마크 상대 강도 반증"
    assert web["macro"]["query"] == query
    uid, = report["hypotheses"]["macro"]["evidence"]
    assert web["macro"]["adopted"] == [uid]
    assert web["macro"]["results"][0]["source_id"] == uid
    source = report["sources"][uid]
    assert source["key"] == article
    assert source["facts"]["summary"] == "발표 직후 변동성 증가"
    assert uid in next(v["evidence"] for v in report["evaluation"]["verdicts"] if v["target"] == "macro")


def test_sector_momentum_selection(client, monkeypatch):
    """3M·6M·9M·12M 수익률이 모두 양수인 섹터만 선별한다. 1M 하락과 짧은 이력을 구분한다."""
    # Given
    original = httpx.get
    day = 86400

    def trend(url, *, params, **kwargs):
        response = original(url, params=params, **kwargs)
        symbol = url.rsplit("/", 1)[1]
        if symbol not in ("XLF", "XLE", "XLV", "XLY") or params["interval"] != "1d":
            return response
        data = response.json()
        result = data["chart"]["result"][0]
        closes = result["indicators"]["quote"][0]["close"]
        end = params["period2"]
        for i, at in enumerate(result["timestamp"]):
            age = (end - at) // day
            if symbol == "XLF" and age > 20:  # 모든 기간 상승
                closes[i] = 90
            elif symbol == "XLE" and age > 20:  # 3M만 하락
                closes[i] = 110 if 80 < age < 100 else 90
            elif symbol == "XLV" and age > 20:  # 1M만 하락
                closes[i] = 110 if age < 40 else 90
            elif symbol == "XLY" and age > 20:
                closes[i] = 90 if age < 200 else None  # 9M 이전 이력 없음
        return httpx.Response(200, request=response.request, json=data)

    monkeypatch.setattr(httpx, "get", trend)

    # When
    detail = submit(client, "US")

    # Then
    assert detail["status"] == "succeeded", detail["error"]
    findings = detail["result"]["findings"]
    assert findings["momentum_sectors"] == ["XLF", "XLV"]
    returns = {row["sector"]: row["returns_pct"] for row in findings["inputs"]["prices"]}
    assert returns["XLV"]["1M"] < 0 < returns["XLV"]["3M"]
    assert returns["XLY"]["6M"] > 0 and returns["XLY"]["9M"] is None
    page = client.get(f"/analyses/{detail['id']}").text
    assert "모두 양수인 섹터: <strong>XLF, XLV</strong>" in page
