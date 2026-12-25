from threading import Barrier, Event

import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.runnables import RunnableLambda

from app.analysts import market as analyst
from app.main import app
from app.repositories.analysis import AnalysisRow


def submit(client, market="US", as_of=None):
    response = client.post("/v1/analyses/market", json={"market": market, "as_of": as_of})
    assert response.status_code == 202
    return client.get(f"/v1/analyses/{response.json()['id']}").json()


def latest(client, market="US"):
    return client.get("/v1/market/latest", params={"market": market}).json()


def rankings(client, market="US"):
    return client.get("/v1/sectors/rankings", params={"market": market}).json()


@pytest.mark.parametrize("path", ["/v1/market/latest", "/v1/sectors/rankings"])
def test_empty_and_invalid_market(client, path):
    """첫 보고서가 없으면 404를, 시장 누락이나 잘못된 시장은 422를 반환한다."""
    # Given
    queries = [{"market": "US"}, {}, {"market": "UK"}]

    # When
    responses = [client.get(path, params=query) for query in queries]

    # Then
    assert [response.status_code for response in responses] == [404, 422, 422]


def test_latest_is_market_specific_and_uses_as_of(client):
    """다른 시장이나 더 과거의 분석이 나중에 끝나도 시장별 최신 보고서와 순위가 유지된다."""
    # Given
    us = submit(client)
    kr = submit(client, "KR")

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
        assert rankings(client, market) == {
            "analysis_id": report["id"], "market": market, "as_of": report["as_of"],
            "rankings": report["result"]["findings"]["rankings"],
        }


def test_latest_excludes_failed_verification_and_legacy(client):
    """같은 기준일에는 나중에 완료된 보고서를 선택하며 검증 실패와 이전 형식은 제외한다."""
    # Given
    first = submit(client)
    second = submit(client)
    before = latest(client)

    # When
    with app.state.repository.sessions.begin() as session:
        session.get(AnalysisRow, second["id"]).verification_status = "failed"
    after = latest(client)
    with app.state.repository.sessions.begin() as session:
        row = session.get(AnalysisRow, first["id"])
        row.result = {k: v for k, v in row.result.items() if k != "findings"}
    legacy = client.get(f"/v1/analyses/{first['id']}")
    response = client.get("/v1/market/latest?market=US")

    # Then
    assert before == second
    assert after == first
    assert legacy.status_code == 200
    assert response.status_code == 404


@pytest.mark.parametrize("order", [("sector", "macro", "sentiment"), ("sentiment", "macro", "sector")])
def test_parallel_analysts(client, monkeypatch, order):
    """세 노드를 동시에 시작해 응답 순서를 바꿔도 각 출처와 해석이 한 번씩 보고서에 들어간다."""
    # Given
    barrier = Barrier(3, timeout=5)
    ready = {name: Event() for name in order}
    ready[order[0]].set()
    completed = []
    original = analyst.market_model

    def ordered_model(node, source_id, summary):
        def respond(prompt):
            barrier.wait()
            assert ready[node].wait(5)
            message = original(node, source_id, summary).invoke(prompt)
            completed.append(node)
            if len(completed) < len(order):
                ready[order[len(completed)]].set()
            return message

        return RunnableLambda(respond)

    monkeypatch.setattr(analyst, "market_model", ordered_model)

    # When
    result = submit(client)["result"]

    # Then
    assert completed == list(order)
    findings = result["findings"]
    for node in order:
        assert findings[node]["source_id"] == findings["inputs"]["source_ids"][node]
        assert result["summary"].count(findings[node]["summary"]) == 1


def test_invalid_model_response_preserves_previous_report(client, monkeypatch):
    """매크로 응답 형식이 잘못되면 실패 원인을 남기고 기존 최신 보고서와 순위를 보존한다."""
    # Given
    first = submit(client)
    previous = rankings(client)
    original = analyst.market_model

    def malformed(node, source_id, summary):
        if node == "macro":
            return FakeListChatModel(responses=['{"summary": null}'])
        return original(node, source_id, summary)

    monkeypatch.setattr(analyst, "market_model", malformed)

    # When
    failed = submit(client, as_of="2025-01-04")

    # Then
    assert failed["status"] == "failed"
    assert failed["error"] == "macro_invalid_response"
    assert failed["result"] is None
    assert latest(client) == first
    assert rankings(client) == previous
