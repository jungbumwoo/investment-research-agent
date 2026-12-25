"""별도 시세 MySQL의 일봉을 읽는다. 이 DB는 다른 서비스가 적재하므로 조회만 한다."""

from datetime import date, datetime, time, timedelta
from functools import lru_cache

from sqlalchemy import Column, DateTime, Integer, MetaData, Numeric, String, Table, create_engine, event, func, select
from sqlalchemy.exc import SQLAlchemyError

from app.config import market_database_url
from app.domain.analysis import Candle
from app.domain.market import Market

EXCHANGES = {"US": ("NASDAQ", "NYSE"), "KR": ("KRX",)}
TABLES = {"US": "ohlcv_stock_america", "KR": "ohlcv_stock_korea"}

metadata = MetaData()
exchange = Table("exchange", metadata,
                 Column("id", Integer, primary_key=True), Column("code", String(32)))
instrument = Table("instrument", metadata,
                   Column("id", Integer, primary_key=True), Column("exchange_id", Integer),
                   Column("symbol", String(64)))
interval_dim = Table("interval_dim", metadata,
                     Column("id", Integer, primary_key=True), Column("code", String(8)))
ohlcv = {
    market: Table(name, metadata,
                  Column("instrument_id", Integer, primary_key=True),
                  Column("interval_id", Integer, primary_key=True),
                  Column("ts", DateTime, primary_key=True),
                  Column("open", Numeric(20, 4)), Column("high", Numeric(20, 4)),
                  Column("low", Numeric(20, 4)), Column("close", Numeric(20, 4)),
                  Column("volume", Integer), Column("is_final", Integer))
    for market, name in TABLES.items()
}


class MarketDatabaseUnavailable(Exception):
    """접속 정보가 없거나 조회에 실패했다."""


@lru_cache
def engine_for(url: str):
    options = {"connect_args": {"connect_timeout": 3}} if url.startswith("mysql") else {}
    engine = create_engine(url, pool_pre_ping=True, **options)
    if engine.dialect.name == "mysql":
        event.listen(engine, "connect", read_only)
    return engine


def read_only(connection, _record):
    """이 서비스는 시세 DB에 쓰지 않는다. 세션에서 쓰기를 거부하게 한다."""
    with connection.cursor() as cursor:
        cursor.execute("SET SESSION TRANSACTION READ ONLY")


def trading_date(ts: datetime) -> date:
    """UTC로 저장된 일봉 시작 시각에서 가장 가까운 0시의 날짜가 거래일이다.

    거래일 0시 UTC와, 거래소나 수집기 현지 0시를 UTC로 바꾼 값(±12시간 이내)을 모두 읽는다.
    """
    return (ts + timedelta(hours=12)).date()


def daily_bars(market: Market, symbol: str, start: date, end: date) -> dict[date, Candle] | None:
    """start~end 거래일의 확정 일봉을 날짜순으로 돌려준다. 등록되지 않은 종목이면 None이다."""
    url = market_database_url()
    if not url:
        raise MarketDatabaseUnavailable("market database is not configured")
    lower, upper = (
        datetime.combine(day, time()) - timedelta(hours=12) for day in (start, end + timedelta(days=1))
    )
    table = ohlcv[market]
    if market == "KR":
        symbol = symbol.removesuffix(".KS").removesuffix(".KQ")
    daily = select(interval_dim.c.id).where(interval_dim.c.code == "1d").scalar_subquery()
    try:
        with engine_for(url).connect() as connection:
            ids = connection.scalars(
                select(instrument.c.id).join(exchange, exchange.c.id == instrument.c.exchange_id)
                .where(instrument.c.symbol == symbol, exchange.c.code.in_(EXCHANGES[market]))
            ).all()
            if not ids:
                return None
            # 같은 심볼이 두 거래소에 등록돼 있으면 가장 최근까지 적재된 쪽을 쓴다.
            chosen = connection.scalar(
                select(table.c.instrument_id)
                .where(table.c.instrument_id.in_(ids), table.c.interval_id == daily)
                .group_by(table.c.instrument_id)
                .order_by(func.max(table.c.ts).desc(), func.count().desc()).limit(1)
            )
            rows = connection.execute(
                select(table).where(
                    table.c.instrument_id == chosen, table.c.interval_id == daily,
                    table.c.is_final == 1, table.c.ts >= lower, table.c.ts < upper,
                ).order_by(table.c.ts)
            ).all()
    except SQLAlchemyError as exc:
        raise MarketDatabaseUnavailable(type(exc).__name__) from exc
    bars = {}
    for row in rows:
        day = trading_date(row.ts)
        bars[day] = Candle(date=day, open=row.open, high=row.high, low=row.low,
                           close=row.close, volume=row.volume)
    return bars
