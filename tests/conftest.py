import os
from uuid import uuid4

import pytest


@pytest.fixture(autouse=True)
def no_real_market_database(monkeypatch):
    """셸에 .env를 불러온 상태에서도 테스트가 실제 시세 DB에 접속하지 않게 한다."""
    monkeypatch.delenv("MARKET_DATABASE_URL", raising=False)


@pytest.fixture
def market_db(tmp_path, monkeypatch):
    """AAPL과 005930의 일봉만 있는 임시 시세 DB. add(시장, 심볼, 날짜들)로 종목을 더 넣는다."""
    from datetime import UTC, date, datetime, time
    from zoneinfo import ZoneInfo

    import exchange_calendars as xc
    from sqlalchemy import create_engine, insert, select

    from app.providers import market_db as db

    url = f"sqlite:///{tmp_path / 'market.db'}"
    engine = create_engine(url)
    db.metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(insert(db.exchange), [
            {"id": 1, "code": "KRX"}, {"id": 2, "code": "NASDAQ"}, {"id": 3, "code": "NYSE"},
        ])
        connection.execute(insert(db.interval_dim), [{"id": 7, "code": "1d"}])

    def sessions(market, start=date(2023, 10, 2), end=date(2025, 1, 3)):
        calendar = xc.get_calendar({"US": "XNYS", "KR": "XKRX"}[market])
        return [day.date() for day in calendar.sessions_in_range(start, end)]

    def add(market, symbol, days=None, close=101, exchange_id=None):
        with engine.begin() as connection:
            uid = len(connection.execute(select(db.instrument)).all()) + 1
            connection.execute(insert(db.instrument), [{
                "id": uid, "symbol": symbol,
                "exchange_id": exchange_id or (1 if market == "KR" else 2),
            }])
            connection.execute(insert(db.ohlcv[market]), [{
                "instrument_id": uid, "interval_id": 7,
                "ts": datetime.combine(day, time(), ZoneInfo("Asia/Seoul")).astimezone(UTC).replace(tzinfo=None),
                "open": 100, "high": max(102, close), "low": 99, "close": close,
                "volume": 500, "is_final": 1,
            } for day in (days or sessions(market))])

    add("US", "AAPL")
    add("KR", "005930")
    monkeypatch.setenv("MARKET_DATABASE_URL", url)
    add.sessions = sessions
    yield add
    engine.dispose()


@pytest.fixture
def migrated_database(tmp_path, monkeypatch, market_db):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine

    mysql_url = os.getenv("TEST_MYSQL_URL")
    if not mysql_url:
        monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'research.db'}")
        command.upgrade(Config("alembic.ini"), "head")
        yield
        return

    # 테스트마다 직접 만든 임시 스키마만 사용하고 정리한다.
    admin = create_engine(mysql_url, isolation_level="AUTOCOMMIT")
    schema = f"test_research_{uuid4().hex}"
    try:
        with admin.connect() as connection:
            connection.exec_driver_sql(f"CREATE DATABASE {schema} CHARACTER SET utf8mb4")
            try:
                url = admin.url.set(database=schema)
                monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
                command.upgrade(Config("alembic.ini"), "head")
                yield
            finally:
                connection.exec_driver_sql(f"DROP DATABASE {schema}")
    finally:
        admin.dispose()


@pytest.fixture
def client(migrated_database):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        yield client


@pytest.fixture
def market_http(monkeypatch):
    """테스트 프로세스에서만 시세, 기사 및 모델의 HTTP 전송을 대체한다."""
    import httpx

    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")

    def get(url, *, params, **kwargs):
        request = httpx.Request("GET", url)
        assert "finance.yahoo.com" in url
        start, end = params["period1"], params["period2"]
        step = 300 if params["interval"] == "5m" else 86400
        timestamps = list(range(start, end, step)) if step == 300 else list(range(end - 3600, start, -step))[::-1]
        quotes = {key: [value] * len(timestamps) for key, value in (
            ("open", 100), ("high", 102), ("low", 99), ("close", 101), ("volume", 500)
        )}
        # 각 시장의 두 번째 기준은 일간 하락, 장중 하락 후 반등으로 설정한다.
        if url.endswith(("/QQQ", "/%5EKQ11", "/^KQ11")):
            if step == 86400:
                quotes["close"][-1] = 99
            else:
                quotes["close"] = [100] * len(timestamps)
                quotes["close"][2] = 98
                quotes["close"][-1] = 99
        result = {"timestamp": timestamps, "indicators": {"quote": [quotes]}}
        return httpx.Response(200, request=request, json={"chart": {"result": [result]}})

    def post(url, *, json, **kwargs):
        from json import loads, dumps
        prompt = json["input"] if "input" in json else json["messages"][0]["content"]
        data = loads(prompt.split("\n")[-1].split(": ", 1)[-1])
        model = json["model"]
        if "anthropic.com" in url:
            arguments = [
                dict(target=key, evidence=[], alternative="대안", impact="제한적", opinion="검색 근거 부족")
                for key in data["hypotheses"]
            ]
            assert json["tools"][0]["name"] == "web_search"
            answer = dict(purpose="독립 반론 검토", citations=[], analysis={"arguments": arguments})
            body = {"content": [
                {"type": "server_tool_use", "name": "web_search", "id": "srv_1",
                 "input": {"query": "벤치마크 상대 강도 반증"}},
                {"type": "web_search_tool_result", "tool_use_id": "srv_1", "content": []},
                {"type": "text", "text": dumps(answer)},
            ]}
        else:
            assert "openai.com" in url
            if "counter" in data:
                verdicts = [dict(target=key, decision="유보", reason="한계", evidence=h["evidence"])
                            for key, h in data["hypotheses"].items()]
                output = dict(verdicts=verdicts, summary="종합", uncertainty="자료 부족")
            elif "sources" in data:
                name = data["analyst"]
                output = dict(segment="daily", observation="관측", summary=name,
                              evidence=[next(iter(data["sources"]))], limitation="제한")
            else:
                output = {"benchmarks": {}}
                for symbol, benchmark in data["benchmarks"].items():
                    action = benchmark["price_action"]
                    verdict = {key: action[key] for key in ("daily", "pattern", "turning_at", "segments")}
                    verdict["rationale"] = f"{symbol} 관측 수익률 기준"
                    output["benchmarks"][symbol] = verdict
            if "input" in json:
                assert url.endswith("/responses")
                assert json["tools"] == [{"type": "web_search"}]
                assert "web_search_call.action.sources" in json["include"]
                answer = dict(purpose="시장 관측 근거 검색", citations=[], analysis=output)
                body = {"output": [
                    {"type": "web_search_call", "status": "completed", "id": "ws_" + name,
                     "action": {"type": "search", "queries": [name + " 현지 기사"], "sources": []}},
                    {"type": "message", "content": [{"type": "output_text", "text": dumps(answer)}]},
                ]}
            else:
                body = {"choices": [{"message": {"content": dumps(output)}}]}
        return httpx.Response(200, request=httpx.Request("POST", url), json={**body, "model": model})

    monkeypatch.setattr(httpx, "get", get)
    monkeypatch.setattr(httpx, "post", post)
