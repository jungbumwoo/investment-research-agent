from datetime import date, datetime

import pytest

from app.analysts.stock import months_before, stock_report
from app.providers import market_data
from app.providers.market_data import Evidence, daily
from app.providers.market_db import trading_date

DAY = date(2025, 1, 3)


def test_stock_history_uses_bar_on_or_before_each_period(market_db):
    """각 시점이 휴장일이면 직전 거래일의 일봉을 넘긴다."""
    report = stock_report("US", "AAPL", DAY)

    assert report.latest.date == DAY
    assert [(item.period, item.candle.date, item.truncated) for item in report.history] == [
        ("1M", date(2024, 12, 3), False), ("3M", date(2024, 10, 3), False),
        ("6M", date(2024, 7, 3), False), ("9M", date(2024, 4, 3), False),
        ("12M", date(2024, 1, 3), False),
    ]


def test_recent_listing_returns_earliest_bar(market_db):
    """상장 이력이 짧으면 없는 시점은 가장 이른 일봉으로 채우고 표시한다."""
    market_db("US", "NEW", market_db.sessions("US", date(2024, 9, 16)))

    report = stock_report("US", "NEW", DAY)

    assert [item.truncated for item in report.history] == [False, False, True, True, True]
    assert {item.candle.date for item in report.history[2:]} == {date(2024, 9, 16)}


def test_months_before_clamps_to_month_end():
    assert months_before(date(2025, 3, 31), 1) == date(2025, 2, 28)
    assert months_before(date(2025, 1, 15), 12) == date(2024, 1, 15)


@pytest.mark.parametrize(("symbol", "status"), [("NOPE", 422), ("005930", 422)])
def test_unknown_symbol(client, symbol, status):
    response = client.post(f"/v1/analyses/stocks/{symbol}", json={"market": "US"})

    assert response.status_code == status


def test_unconfigured_database_rejects_stock_analysis(client, monkeypatch):
    monkeypatch.delenv("MARKET_DATABASE_URL")

    response = client.post("/v1/analyses/stocks/AAPL", json={"market": "US"})

    assert response.status_code == 503


def test_daily_prefers_complete_database_series(market_db, monkeypatch):
    """DB에 21거래일이 모두 있으면 Yahoo를 호출하지 않는다. 같은 심볼은 최근 자료가 있는 쪽을 쓴다."""
    market_db("US", "XLK", market_db.sessions("US", end=date(2024, 6, 28)), close=50, exchange_id=2)
    market_db("US", "XLK", close=150, exchange_id=3)
    monkeypatch.setattr(market_data, "chart", lambda *args: pytest.fail("Yahoo called"))
    book = Evidence("price")

    record, rows = daily(book, "US", "XLK", DAY)

    assert record.dataset == "Market DB daily"
    assert len(rows) == 21 and rows[-1]["close"] == 150
    uid = book.add(record, "XLK/1d", record.end, {})
    assert book.sources[uid].publisher == "Market DB"


@pytest.mark.parametrize("symbol", ["^GSPC", "STALE"])
def test_daily_falls_back_to_yahoo(market_db, market_http, symbol):
    """DB에 없는 종목이나 최신 일봉이 빠진 종목은 시계열 전체를 Yahoo에서 읽는다."""
    market_db("US", "STALE", market_db.sessions("US", end=date(2024, 12, 31)))

    record, rows = daily(Evidence("price"), "US", symbol, DAY)

    assert record.dataset == "Yahoo Finance chart"
    assert rows[-1]["close"] == 101


def test_stale_database_does_not_mark_long_history_as_truncated(market_db):
    """적재가 기준일보다 밀려도 마지막 일봉 기준의 12개월 전 일봉을 찾는다."""
    report = stock_report("US", "AAPL", date(2025, 6, 30))

    assert report.trading_date == DAY
    assert not any(item.truncated for item in report.history)


@pytest.mark.parametrize("ts", [
    datetime(2026, 12, 24),  # 거래일 0시 UTC
    datetime(2026, 12, 23, 15),  # 서울 0시
    datetime(2026, 12, 24, 5),  # 뉴욕 0시
])
def test_trading_date_from_utc_bar_start(ts):
    assert trading_date(ts) == date(2026, 12, 24)


def test_daily_reads_earlier_periods_from_database(market_db, monkeypatch):
    """기간 수익률용 과거 일봉은 순서와 관계없이 DB에서 함께 읽는다."""
    market_db("US", "XLK")
    monkeypatch.setattr(market_data, "chart", lambda *args: pytest.fail("Yahoo called"))

    record, rows = daily(Evidence("sector"), "US", "XLK", DAY, [date(2024, 12, 3), date(2024, 1, 3)])

    assert record.dataset == "Market DB daily"
    assert len(rows) == 23 and all(rows)
