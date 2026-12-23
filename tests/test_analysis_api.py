from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.main import app
from app.repositories.analysis import WatchlistRow


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'research.db'}")
    command.upgrade(Config("alembic.ini"), "head")
    with TestClient(app) as client:
        yield client


@pytest.mark.parametrize(
    ("path", "market", "symbol", "timezone", "currency", "data_as_of"),
    [
        ("market", "US", None, "America/New_York", "USD", "2025-01-03T16:00:00-05:00"),
        ("stocks/AAPL", "US", "AAPL", "America/New_York", "USD", "2025-01-03T16:00:00-05:00"),
        ("stocks/005930", "KR", "005930", "Asia/Seoul", "KRW", "2025-01-03T15:30:00+09:00"),
    ],
)
def test_analysis_round_trip(client, path, market, symbol, timezone, currency, data_as_of):
    submitted = client.post(f"/v1/analyses/{path}", json={"market": market})
    assert submitted.status_code == 202
    analysis_id = submitted.json()["id"]

    completed = client.get(f"/v1/analyses/{analysis_id}")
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
    assert {key: value for key, value in result.items() if key != "summary"} == {
        "market": market,
        "symbol": symbol,
        "trading_date": "2025-01-03",
        "timezone": timezone,
        "currency": currency,
        "data_as_of": data_as_of,
    }


@pytest.mark.parametrize("path", ["market", "stocks/AAPL"])
@pytest.mark.parametrize("body", [{}, {"market": "UK"}])
def test_invalid_market(client, path, body):
    assert client.post(f"/v1/analyses/{path}", json=body).status_code == 422


def test_symbol_must_match_market(client):
    response = client.post("/v1/analyses/stocks/005930", json={"market": "US"})
    assert response.status_code == 422


def test_explicit_as_of(client):
    response = client.post("/v1/analyses/market", json={"market": "KR", "as_of": "2025-01-05"})
    assert response.status_code == 202
    detail = client.get(f"/v1/analyses/{response.json()['id']}").json()
    assert detail["as_of"] == "2025-01-05"
    assert detail["result"]["trading_date"] == "2025-01-03"

    response = client.post("/v1/analyses/market", json={"market": "KR", "as_of": "2025-01-02"})
    assert response.status_code == 422


@pytest.mark.parametrize("analysis_id", [str(uuid4()), "not-a-uuid"])
def test_unknown_analysis(client, analysis_id):
    assert client.get(f"/v1/analyses/{analysis_id}").status_code == 404


def test_watchlist_seeded_and_empty(client):
    seeded = client.get("/v1/watchlist")
    assert seeded.status_code == 200
    assert seeded.json() == [
        {"market": "KR", "symbol": "005930"},
        {"market": "US", "symbol": "AAPL"},
    ]

    with app.state.repository.sessions.begin() as session:
        session.execute(delete(WatchlistRow))
    empty = client.get("/v1/watchlist")
    assert empty.status_code == 200
    assert empty.json() == []
