from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from threading import Event
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.domain.analysis import AnalysisDetail
from app.main import app
from app.repositories.analysis import AnalysisRow, WatchlistRow
from app.workflows import analysis_workflow

pytestmark = pytest.mark.usefixtures("market_http")


def test_claim_uses_database_creation_time(client):
    """선점하면 DB 생성 시각을 가진 AnalysisDetail을 반환하고 조회 API는 내부 시각을 제외한다."""
    # Given
    repository = app.state.repository
    analysis_id = repository.create("market", "US", None, date(2025, 1, 3))
    with repository.sessions.begin() as session:
        row = session.get(AnalysisRow, str(analysis_id))
        created_at = row.created_at
        row.created_at = created_at - timedelta(seconds=3)

    # When
    claimed = repository.claim(analysis_id)
    detail = client.get(f"/v1/analyses/{analysis_id}").json()

    # Then
    assert type(claimed) is AnalysisDetail
    assert claimed.created_at == created_at - timedelta(seconds=3)
    assert not hasattr(claimed, "claimed_at")
    assert detail["status"] == "running"
    assert "created_at" not in detail
    assert "claimed_at" not in detail


@pytest.mark.parametrize(
    ("path", "market", "symbol", "timezone", "currency", "data_as_of"),
    [
        ("market", "US", None, "America/New_York", "USD", "2025-01-03T16:00:00-05:00"),
        ("stocks/AAPL", "US", "AAPL", "America/New_York", "USD", "2025-01-03T16:00:00-05:00"),
        ("stocks/005930", "KR", "005930", "Asia/Seoul", "KRW", "2025-01-03T15:30:00+09:00"),
    ],
)
def test_analysis_round_trip(client,
                             path,
                             market,
                             symbol,
                             timezone,
                             currency,
                             data_as_of):
    """시장·종목 분석을 제출하고 ID로 조회하면 요청에 맞는 노드와 시장별 데이터가 반환된다."""
    # Given
    body = {"market": market, "as_of": "2025-01-03"}

    # When
    submitted = client.post(f"/v1/analyses/{path}", json=body)
    analysis_id = submitted.json()["id"]
    completed = client.get(f"/v1/analyses/{analysis_id}")

    # Then
    assert submitted.status_code == 202
    assert completed.status_code == 200
    detail = completed.json()
    assert detail["id"] == analysis_id
    assert detail["kind"] == ("stock" if symbol is not None else "market")
    assert detail["market"] == market
    assert detail["symbol"] == symbol
    assert detail["as_of"] == "2025-01-03"
    assert detail["status"] == "succeeded"
    assert detail["verification_status"] == "not_checked"
    assert detail["error"] is None
    result = detail["result"]
    assert result["summary"]
    if symbol is None:
        assert len(result["model_runs"]) == 6
    else:
        assert [item["period"] for item in result["history"]] == ["1M", "3M", "6M", "9M", "12M"]
    result = {key: value for key, value in result.items() if key in {
        "market", "symbol", "trading_date", "timezone", "currency", "data_as_of", "workflow_node", "summary",
    }}
    assert {key: value for key, value in result.items() if key != "summary"} == {
        "market": market,
        "symbol": symbol,
        "trading_date": "2025-01-03",
        "timezone": timezone,
        "currency": currency,
        "data_as_of": data_as_of,
        "workflow_node": "stock_analysis" if symbol is not None else "market_analysis",
    }


@pytest.mark.parametrize("path", ["market", "stocks/AAPL"])
@pytest.mark.parametrize("body", [{}, {"market": "UK"}])
def test_invalid_market(client, path, body):
    """시장 코드가 누락되거나 지원 범위를 벗어나면 분석 요청에 422를 반환한다."""
    # Given
    url = f"/v1/analyses/{path}"

    # When
    response = client.post(url, json=body)

    # Then
    assert response.status_code == 422


def test_symbol_must_match_market(client):
    """한국 종목 005930을 미국 시장으로 분석 요청하면 API가 422를 반환한다."""
    # Given
    symbol = "005930"
    body = {"market": "US"}

    # When
    response = client.post(f"/v1/analyses/stocks/{symbol}", json=body)

    # Then
    assert response.status_code == 422


def test_explicit_as_of(client):
    """거래일 이후를 기준일로 지정하면 요청한 기준일과 거래일이 구분되어 조회된다."""
    # Given
    body = {"market": "KR", "as_of": "2025-01-05"}

    # When
    response = client.post("/v1/analyses/market", json=body)
    detail = client.get(f"/v1/analyses/{response.json()['id']}").json()

    # Then
    assert response.status_code == 202
    assert detail["as_of"] == "2025-01-05"
    assert detail["result"]["trading_date"] == "2025-01-03"


def test_as_of_before_calendar(client):
    """거래소 달력 범위보다 이른 기준일로 시장 분석을 요청하면 422를 반환한다."""
    # Given
    body = {"market": "KR", "as_of": "1900-01-02"}

    # When
    response = client.post("/v1/analyses/market", json=body)

    # Then
    assert response.status_code == 422


@pytest.mark.parametrize("analysis_id", [str(uuid4()), "not-a-uuid"])
def test_unknown_analysis(client, analysis_id):
    """저장되지 않았거나 UUID 형식이 잘못된 분석 ID로 조회하면 404를 반환한다."""
    # Given
    url = f"/v1/analyses/{analysis_id}"

    # When
    response = client.get(url)

    # Then
    assert response.status_code == 404


def test_watchlist_seeded(client):
    """초기 관심 종목을 조회하면 한국과 미국의 시드 종목을 시장 순으로 반환한다."""
    # Given
    expected = [
        {"market": "KR", "symbol": "005930"},
        {"market": "US", "symbol": "AAPL"},
    ]

    # When
    response = client.get("/v1/watchlist")

    # Then
    assert response.status_code == 200
    assert response.json() == expected


def test_watchlist_empty(client):
    """관심 종목을 모두 삭제한 뒤 조회하면 200과 빈 목록을 반환한다."""
    # Given
    with app.state.repository.sessions.begin() as session:
        session.execute(delete(WatchlistRow))

    # When
    response = client.get("/v1/watchlist")

    # Then
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.parametrize("failure", ["exception", "missing_report"])
def test_node_failure_is_persisted(migrated_database, monkeypatch, failure):
    """시장 분석 노드가 예외를 던지거나 보고서를 반환하지 않으면 실패 상태와 오류 코드가 조회된다."""
    # Given
    def failing_node(state):
        if failure == "exception":
            raise RuntimeError("injected node failure")
        return {"result": None}

    monkeypatch.setattr(analysis_workflow, "market_analysis", failing_node)

    # When
    with TestClient(app) as client:
        response = client.post("/v1/analyses/market", json={"market": "US"})
        detail = client.get(f"/v1/analyses/{response.json()['id']}").json()

    # Then
    assert response.status_code == 202
    assert detail["status"] == "failed"
    assert detail["error"] == "analysis_failed"
    assert detail["result"] is None


def test_requests_can_continue_while_analysis_is_running(migrated_database, monkeypatch):
    """시장 분석이 대기하는 동안 관심 종목 조회가 응답하고 대기 해제 후 분석이 성공한다."""
    # Given
    entered = Event()
    release = Event()
    market_node = analysis_workflow.market_analysis

    def waiting_node(state):
        entered.set()
        if not release.wait(timeout=10):
            raise TimeoutError("test did not release the analysis node")
        return market_node(state)

    monkeypatch.setattr(analysis_workflow, "market_analysis", waiting_node)

    # When
    with TestClient(app) as client, ThreadPoolExecutor() as pool:
        submission = pool.submit(client.post, "/v1/analyses/market", json={"market": "US"})
        try:
            assert entered.wait(timeout=5)
            watchlist = client.get("/v1/watchlist")
            finished_during_lookup = submission.done()
        finally:
            release.set()
        response = submission.result(timeout=5)
        detail = client.get(f"/v1/analyses/{response.json()['id']}").json()

    # Then
    assert watchlist.status_code == 200
    assert not finished_during_lookup
    assert response.status_code == 202
    assert detail["status"] == "succeeded"


def test_startup_marks_interrupted_jobs_and_keeps_completed_results(migrated_database):
    """API를 재시작하면 대기·실행 중인 작업은 중단 실패로 기록되고 기존 완료 결과는 유지된다."""
    # Given
    with TestClient(app) as client:
        response = client.post("/v1/analyses/stocks/005930", json={"market": "KR", "as_of": "2025-01-03"})
        assert response.status_code == 202
        completed_id = response.json()["id"]
        repository = app.state.repository
        queued_id = repository.create("market", "US", None, date(2025, 1, 3))
        running_id = repository.create("stock", "KR", "005930", date(2025, 1, 3))
        assert repository.claim(running_id).status == "running"

    # When
    with TestClient(app) as client:
        interrupted = [
            client.get(f"/v1/analyses/{analysis_id}").json()
            for analysis_id in (queued_id, running_id)
        ]
        completed = client.get(f"/v1/analyses/{completed_id}").json()

    # Then
    for detail in interrupted:
        assert detail["status"] == "failed"
        assert detail["error"] == "analysis_interrupted"
        assert detail["result"] is None
    assert completed["status"] == "succeeded"
    assert completed["result"]["symbol"] == "005930"
    assert completed["result"]["workflow_node"] == "stock_analysis"
