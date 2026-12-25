from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from math import isfinite
from statistics import mean
from urllib.parse import quote
from zoneinfo import ZoneInfo

import exchange_calendars as xc
import httpx

from app.domain.market import Market, SectorPrices
from app.domain.research import Benchmark, BenchmarkReport, Search, Segment, Source
from app.quantitative.price_action import complete_path, pct, price_action, volatility


class MarketError(Exception):
    """분석 ID로 조회 가능한 오류 코드만 전달한다."""


CALENDARS = {"US": "XNYS", "KR": "XKRX"}
ZONES = {"US": "America/New_York", "KR": "Asia/Seoul"}
BENCHMARKS = {
    "US": {"^GSPC": "S&P 500", "QQQ": "Invesco QQQ ETF"},
    "KR": {"^KS11": "KOSPI", "^KQ11": "KOSDAQ Composite"},
}
TURNOVER_ETFS = {"^GSPC": "SPY", "QQQ": "QQQ", "^KS11": "069500.KS", "^KQ11": "229200.KS"}
SECTORS = {
    "US": ("XLK", "XLF", "XLE", "XLV", "XLY", "XLP", "XLI", "XLU", "XLB", "XLRE", "XLC"),
    "KR": ("091160.KS", "091170.KS", "091180.KS", "117680.KS", "117700.KS", "117460.KS"),
}


def session(market: Market, day: date):
    calendar = xc.get_calendar(CALENDARS[market])
    zone = ZoneInfo(ZONES[market])
    return tuple(t.to_pydatetime().astimezone(zone) for t in (
        calendar.session_open(day), calendar.session_close(day)
    ))


def trading_day(market: Market, as_of: date | None, now: datetime | None = None) -> date:
    local = (now or datetime.now(UTC)).astimezone(ZoneInfo(ZONES[market]))
    calendar = xc.get_calendar(CALENDARS[market])
    day = calendar.date_to_session(min(as_of or local.date(), local.date()), direction="previous")
    if session(market, day.date())[1] > local:
        day = calendar.previous_session(day)
    if day < calendar.sessions[21]:
        raise ValueError("Insufficient calendar history")
    return day.date()


@dataclass
class Evidence:
    analyst: str
    sources: dict[str, Source] = field(default_factory=dict)
    searches: list[Search] = field(default_factory=list)

    def search(self, dataset, query, start, end):
        record = Search(analyst=self.analyst, dataset=dataset, query=query,
                        start=start, end=end, queried_at=datetime.now(UTC), found=[])
        self.searches.append(record)
        return record

    def add(self, record, key, observed, facts, published=None, publisher="Yahoo Finance"):
        published = published or observed
        if observed.tzinfo is None or published.tzinfo is None:
            raise ValueError("Timezone required")
        if not record.start <= observed <= record.end or published > record.end:
            return
        uid = sha256(f"{key}|{observed.isoformat()}".encode()).hexdigest()[:20]
        self.sources[uid] = Source(id=uid, publisher=publisher, key=key, observed_at=observed,
                                  published_at=published, facts=facts)
        if uid not in record.found:
            record.found.append(uid)
        return uid


def chart(book: Evidence, symbol: str, interval: str, start: datetime, end: datetime):
    record = book.search("Yahoo Finance chart", f"{symbol} {interval}", start, end)
    url = "https://query1.finance.yahoo.com/v8/finance/chart/" + quote(symbol, safe="")
    try:
        response = httpx.get(url, params={
            "period1": int(start.timestamp()), "period2": int(end.timestamp()),
            "interval": interval, "includePrePost": "false",
        }, headers={"User-Agent": "Mozilla/5.0"}, timeout=12)
        response.raise_for_status()
        data = response.json()["chart"]["result"][0]
        series = data["indicators"]["quote"][0]
        bars = {}
        for i, timestamp in enumerate(data["timestamp"]):
            at = datetime.fromtimestamp(timestamp, start.tzinfo)
            if not start <= at < end:
                continue
            row = {key: values[i] for key, values in series.items()}
            if row.get("close") and isfinite(row["close"]) and row["close"] > 0:
                bars[at] = row
        if not bars:
            record.error = "no_data"
        return record, bars
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
        record.error = type(exc).__name__
        return record, {}


def daily(book, market, symbol, day):
    opened, closed = session(market, day)
    record, rows = chart(book, symbol, "1d", opened.replace(hour=0, minute=0) - timedelta(days=60), closed)
    calendar = xc.get_calendar(CALENDARS[market])
    dates = calendar.sessions_window(day, -21)
    by_day = {at.date(): bar for at, bar in rows.items()}
    return record, [by_day.get(d.date()) for d in dates]


def minutes(book, symbol, opened, closed):
    record, rows = chart(book, symbol, "5m", opened, closed)
    return record, {at + timedelta(minutes=5): row["close"] for at, row in rows.items()}


@dataclass
class Observation:
    market: Market
    opened: datetime
    closed: datetime
    benchmarks: dict[str, BenchmarkReport]
    evidence: Evidence

    def segments(self) -> dict[str, Segment]:
        return {
            f"{symbol}:s{i}": segment
            for symbol, benchmark in self.benchmarks.items()
            for i, segment in enumerate(benchmark.price_action.segments)
        }


def observe(market: Market, day: date) -> Observation:
    book = Evidence("price")
    opened, closed = session(market, day)
    benchmarks = {
        symbol: observe_benchmark(book, market, symbol, day, opened, closed)
        for symbol in BENCHMARKS[market]
    }
    return Observation(market, opened, closed, benchmarks, book)


def observe_benchmark(book, market, symbol, day, opened, closed) -> BenchmarkReport:
    record, rows = daily(book, market, symbol, day)
    previous, current = rows[-2:]
    if not previous or not current:
        raise MarketError("price_missing_daily")
    try:
        benchmark = Benchmark(symbol=symbol, opened=opened, closed=closed, previous=previous["close"],
                              **{k: current[k] for k in ("open", "high", "low", "close")})
        if not all(isfinite(v) for v in (benchmark.previous, benchmark.high, benchmark.low)):
            raise ValueError
        if not benchmark.low <= min(benchmark.open, benchmark.close) <= max(
            benchmark.open, benchmark.close
        ) <= benchmark.high:
            raise ValueError
    except (ValueError, KeyError, TypeError):
        raise MarketError("price_invalid_daily") from None
    book.add(record, f"{symbol}/1d/{day}", closed, benchmark.model_dump(mode="json"))
    intraday, bars = minutes(book, symbol, opened, closed)
    action = price_action(benchmark, bars)
    if action.pattern:
        points = complete_path(benchmark, bars)
        facts = action.model_dump(mode="json")
        facts["realized_volatility_pct"] = volatility(points)
        facts["bar_count"] = len(points) - 1
        book.add(intraday, f"{symbol}/5m/{day}", closed, facts)
    else:
        intraday.error = intraday.error or "incomplete_session"
    if current.get("volume") and previous.get("volume"):
        history = [row["volume"] for row in rows[-21:-1] if row and row.get("volume")]
        book.sources[record.found[0]].facts.update(
            volume_change_pct=pct(previous["volume"], current["volume"]),
            volume_vs_20d_pct=pct(mean(history), current["volume"]) if len(history) == 20 else None,
            volume_unit="provider volume, 거래대금 아님",
        )
    return BenchmarkReport(name=BENCHMARKS[market][symbol], **benchmark.model_dump(), price_action=action)


def sector_data(book: Evidence, obs: Observation):
    segments = obs.segments()
    prices = []
    for symbol in SECTORS[obs.market]:
        record, rows = daily(book, obs.market, symbol, obs.closed.date())
        if not all(rows):
            record.error = record.error or "incomplete_history"
            continue
        closes = [row["close"] for row in rows]
        daily_return = pct(closes[-2], closes[-1])
        relative = {
            key: round(daily_return - b.price_action.daily_pct, 8)
            for key, b in obs.benchmarks.items()
        }
        price = SectorPrices(sector=symbol, close_20d_ago=closes[-21],
                             close_5d_ago=closes[-6], close=closes[-1], relative_daily_pp=relative)
        prices.append(price)
        facts = price.model_dump(mode="json")
        facts["return_5d_pct"] = pct(closes[-6], closes[-1])
        facts["return_20d_pct"] = pct(closes[-21], closes[-1])
        facts["daily_return_pct"] = daily_return
        if segments:
            intraday, bars = minutes(book, symbol, obs.opened, obs.closed)
            bars[obs.opened] = rows[-1].get("open")
            for key, segment in segments.items():
                if not bars.get(segment.start) or not bars.get(segment.end):
                    intraday.error = intraday.error or "incomplete_segments"
                    continue
                change = pct(bars[segment.start], bars[segment.end])
                book.add(intraday, f"{symbol}/5m/{key}/{segment.end}", segment.end, {
                    "segment": key, "start": segment.start.isoformat(), "etf": symbol,
                    "return_pct": change, "relative_pp": round(change - segment.return_pct, 8),
                })
        book.add(record, f"{symbol}/1d/{obs.closed.date()}", obs.closed, facts)
    if not prices:
        raise MarketError("sector_missing_prices")
    return prices


def sentiment_data(book: Evidence, obs: Observation):
    for benchmark in obs.benchmarks.values():
        prior_volatility(book, obs.market, benchmark)
    risk, safe = ("SPY", "GLD") if obs.market == "US" else ("069500.KS", "132030.KS")
    for symbol in (risk, safe):
        record, bars = minutes(book, symbol, obs.opened, obs.closed)
        start, end = obs.opened + timedelta(minutes=5), obs.closed
        if start in bars and end in bars:
            book.add(record, f"{symbol}/5m/{end}", end, {
                "asset": symbol, "role": "risk" if symbol == risk else "safe",
                "currency": "USD" if obs.market == "US" else "KRW",
                "from": start.isoformat(), "return_pct": pct(bars[start], bars[end]),
            })


def prior_volatility(book: Evidence, market: Market, b: Benchmark):
    prior = xc.get_calendar(CALENDARS[market]).previous_session(b.closed.date()).date()
    opened, closed = session(market, prior)
    record, bars = minutes(book, b.symbol, opened, closed)
    prior_open = bars.get(opened + timedelta(minutes=5))
    if prior_open:
        # 이전 거래일의 시가도 같은 공급자의 일봉을 사용한다.
        previous, rows = daily(book, market, b.symbol, prior)
        if rows[-1] and rows[-1].get("open"):
            points = complete_path(b.model_copy(update={"opened": opened, "closed": closed,
                                                       "open": rows[-1]["open"]}), bars)
            if points:
                book.add(record, f"{b.symbol}/5m/{prior}", closed,
                         {"realized_volatility_pct": volatility(points), "open_dataset": previous.query})


def contributions(members, periods):
    result = {}
    for period in periods:
        coverage = 0
        sectors = {}
        for member in members:
            point = member["periods"].get(period)
            if not point or point.get("weight") is None:
                continue
            if not all(isfinite(point[key]) for key in ("weight", "start", "end")):
                raise ValueError
            if not 0 < point["weight"] <= 1 or point["start"] <= 0 or point["end"] <= 0:
                raise ValueError
            sector = member["sector"]
            coverage += point["weight"]
            sectors[sector] = sectors.get(sector, 0) + point["weight"] * pct(point["start"], point["end"])
        if coverage > 1.00001:
            raise ValueError
        result[period] = {"coverage": coverage, "contribution_pp": sectors or None}
    return result


def breadth(members):
    moves = []
    highs = lows = eligible = 0
    averages = {20: [], 200: []}
    for member in members:
        history = member["closes"]
        if len(history) < 2 or min(history) <= 0 or not all(map(isfinite, history)):
            raise ValueError
        moves.append(history[-1] - history[-2])
        for window, values in averages.items():
            if len(history) >= window:
                values.append(history[-1] > mean(history[-window:]))
        if member.get("full_52w"):
            eligible += 1
            highs += member["high"] >= member["high_52w"]
            lows += member["low"] <= member["low_52w"]
    up, down = sum(x > 0 for x in moves), sum(x < 0 for x in moves)
    counts = {"up": up, "down": down, "flat": len(moves) - up - down}
    result = dict(counts, ratio=up / down if down else None, highs=highs, lows=lows,
                  excluded_52w=len(moves) - eligible)
    for name, count in counts.items():
        result[name + "_pct"] = 100 * count / len(moves)
    for window, values in averages.items():
        result[f"ma{window}"] = {"eligible": len(values), "above_pct": 100 * mean(values) if values else None}
    return result


def macro_data(book: Evidence, obs: Observation):
    """거래소 마감 이전에 관측된 금리·환율 신호만 제공한다."""
    symbols = ("^TNX", "^IRX", "DX-Y.NYB") if obs.market == "US" else ("KRW=X", "USDJPY=X")
    for symbol in symbols:
        record, bars = minutes(book, symbol, obs.opened, obs.closed)
        if len(bars) < 2:
            record.error = record.error or "no_comparison"
            continue
        start, end = min(bars), max(bars)
        facts = {"symbol": symbol, "from": start.isoformat(), "first": bars[start], "last": bars[end]}
        if symbol in ("^TNX", "^IRX"):
            facts["change_bp"] = round((bars[end] - bars[start]) * 100, 4)
        else:
            facts["change_pct"] = pct(bars[start], bars[end])
        book.add(record, f"{symbol}/5m/{end}", end, facts)


def turnover(book: Evidence, market: Market, b: BenchmarkReport):
    """벤치마크별 ETF 거래대금 추정치를 과거 거래일의 같은 시각과 비교한다."""
    symbol = TURNOVER_ETFS[b.symbol]
    calendar = xc.get_calendar(CALENDARS[market])
    days = calendar.sessions_window(b.closed.date(), -21)
    first = session(market, days[0].date())[0]
    record, rows = chart(book, symbol, "5m", first, b.closed)
    for end in sorted({b.closed, *(s.end for s in b.price_action.segments)}):
        elapsed = end - b.opened
        totals = []
        for day in days:
            opened, closed = session(market, day.date())
            if opened + elapsed > closed:
                totals.append(None)
                continue
            amount = 0
            at = opened
            while at < opened + elapsed:
                row = rows.get(at)
                if row is None or row.get("volume") is None or row["volume"] < 0:
                    amount = None
                    break
                amount += row["volume"] * row["close"]
                at += timedelta(minutes=5)
            totals.append(amount)
        if not totals[-1]:
            record.error = "incomplete_turnover"
            continue
        history = [value for value in totals[:-1] if value]
        book.add(record, f"{symbol}/turnover/{end}", end, {
            "benchmark": b.symbol, "proxy_etf": symbol, "method": "5분 종가 × 거래량 누계", "currency": "USD" if market == "US" else "KRW",
            "estimated_value": totals[-1], "comparable_days": len(history),
            "vs_prior_pct": pct(totals[-2], totals[-1]) if totals[-2] else None,
            "vs_20d_pct": pct(mean(history), totals[-1]) if len(history) == 20 else None,
        })
