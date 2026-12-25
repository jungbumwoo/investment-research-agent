from datetime import datetime, timedelta
from math import log, sqrt

from app.domain.research import Benchmark, PriceAction, Segment


def pct(start: float, end: float) -> float:
    return round((end / start - 1) * 100, 8)


def direction(change: float, flat: float):
    if abs(change) <= flat:
        return "보합"
    return "상승" if change > 0 else "하락"


# 공급자가 마감 직전 봉을 주지 않는 경우가 있어 끝부분에 한해 이만큼의 누락을 허용한다.
MAX_MISSING_TAIL = timedelta(minutes=30)


def complete_path(benchmark: Benchmark, bars: dict[datetime, float]):
    """시가부터 마지막 관측 봉까지의 경로. 중간이 비었거나 끝이 30분 넘게 비면 빈 목록이다."""
    points = [(benchmark.opened, benchmark.open)]
    end = benchmark.opened
    while end < benchmark.closed:
        end += timedelta(minutes=5)
        if not bars.get(end) or bars[end] <= 0:
            break
        points.append((end, bars[end]))
    observed = points[-1][0]
    later = any(observed < at <= benchmark.closed and price and price > 0 for at, price in bars.items())
    if later or benchmark.closed - observed > MAX_MISSING_TAIL:
        return []
    return points


def volatility(points):
    if not points:
        return None
    return sqrt(sum(log(b[1] / a[1]) ** 2 for a, b in zip(points, points[1:]))) * 100


def price_action(benchmark: Benchmark, bars: dict[datetime, float],
                 flat: float = 0.1, reversal: float = 0.3) -> PriceAction:
    daily = pct(benchmark.previous, benchmark.close)
    net = pct(benchmark.open, benchmark.close)
    result = PriceAction(
        flat_pct=flat, reversal_pct=reversal,
        daily=direction(daily, flat), daily_pct=daily, gap_pct=pct(benchmark.previous, benchmark.open),
        intraday_pct=net, pattern=None, turning_at=None, multiple_reversals=False,
        segments=[], missing_reason="정규장 5분봉 누락 또는 조회 불가",
    )
    points = complete_path(benchmark, bars)
    if not points:
        return result
    # 일봉 종가와 마지막 5분봉은 종가 경매 반영 여부가 다를 수 있다.
    first, last = points[0], points[-1]
    candidates = []
    for moment, price in points[1:-1]:
        left, right = pct(first[1], price), pct(price, last[1])
        strength = min(abs(left), abs(right))
        if left * right < 0 and strength >= reversal:
            candidates.append((strength, moment, price, left))
    result.missing_reason = None
    result.observed_until = points[-1][0]
    result.pattern = direction(pct(first[1], last[1]), flat)
    ends = [first, last]
    if candidates:
        _, moment, price, left = max(candidates, key=lambda item: item[0])
        result.turning_at = moment
        result.pattern = "내리다 오름" if left < 0 else "오르다 내림"
        ends.insert(1, (moment, price))
    # 한 저점 근처의 연속 봉을 여러 번의 반전으로 세지 않는다.
    peak = trough = first[1]
    trend = turns = 0
    for _, price in points[1:]:
        if trend <= 0 and pct(trough, price) >= reversal:
            turns += int(trend < 0)
            trend = 1
            peak = price
        elif trend >= 0 and pct(peak, price) <= -reversal:
            turns += int(trend > 0)
            trend = -1
            trough = price
        peak, trough = max(peak, price), min(trough, price)
    result.multiple_reversals = turns > 1
    result.segments = [
        Segment(start=a, end=b, return_pct=pct(x, y))
        for (a, x), (b, y) in zip(ends, ends[1:])
    ]
    return result
