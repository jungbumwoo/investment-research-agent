"""DB 일봉으로 종목 보고서를 만든다. 모델을 호출하지 않는다."""

from calendar import monthrange
from datetime import date, timedelta

import exchange_calendars as xc

from app.domain.analysis import Candle, Market, PeriodCandle, StockReport
from app.providers import market_db
from app.providers.market_data import CALENDARS, ZONES, MarketError, session, trading_day
from app.quantitative.price_action import pct

PERIODS = (1, 3, 6, 9, 12)
# 시세 적재가 기준일보다 1년까지 밀려도 마지막 일봉의 12개월 전을 조회할 수 있는 범위
LOOKBACK = timedelta(days=800)


def months_before(day: date, months: int) -> date:
    year, month = divmod(day.year * 12 + day.month - 1 - months, 12)
    return date(year, month + 1, min(day.day, monthrange(year, month + 1)[1]))


def stock_bars(market: Market, symbol: str, as_of: date | None) -> dict[date, Candle]:
    """기준일까지 마감된 거래일의 일봉. 종목이나 자료가 없으면 MarketError를 낸다."""
    end = trading_day(market, as_of)
    try:
        bars = market_db.daily_bars(market, symbol, end - LOOKBACK, end)
    except market_db.MarketDatabaseUnavailable:
        raise MarketError("market_db_unavailable") from None
    if bars is None:
        raise MarketError("stock_unknown_symbol")
    calendar = xc.get_calendar(CALENDARS[market])
    bars = {day: bar for day, bar in bars.items() if calendar.is_session(day)}
    if not bars:
        raise MarketError("stock_missing_prices")
    return bars


def stock_report(market: Market, symbol: str, as_of: date | None) -> StockReport:
    bars = stock_bars(market, symbol, as_of)
    days = sorted(bars)
    latest = bars[days[-1]]
    history = []
    for months in PERIODS:
        target = months_before(latest.date, months)
        earlier = [day for day in days if day <= target]
        # 상장 이력이 짧으면 조회되는 가장 이른 일봉을 대신 넘긴다.
        candle = bars[earlier[-1] if earlier else days[0]]
        history.append(PeriodCandle(
            period=f"{months}M", target_date=target, candle=candle, truncated=not earlier,
            change_pct=pct(candle.close, latest.close),
        ))
    summary = f"{symbol} {latest.date} 일봉과 1M·3M·6M·9M·12M 이전 일봉입니다."
    short = [item.period for item in history if item.truncated]
    if short:
        summary += f" {'·'.join(short)}은 이력이 짧아 가장 이른 {days[0]} 일봉을 사용했습니다."
    return StockReport(
        workflow_node="stock_analysis", market=market, symbol=symbol, trading_date=latest.date,
        timezone=ZONES[market], currency="USD" if market == "US" else "KRW",
        data_as_of=session(market, latest.date)[1], summary=summary, latest=latest, history=history,
    )
