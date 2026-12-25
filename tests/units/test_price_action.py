from datetime import datetime, timedelta, timezone

import pytest

from app.domain.research import Benchmark
from app.quantitative.price_action import price_action

OPENED = datetime(2026, 12, 24, 9, 0, tzinfo=timezone(timedelta(hours=9)))
CLOSED = OPENED + timedelta(hours=1)
BENCHMARK = Benchmark(symbol="^KS11", opened=OPENED, closed=CLOSED,
                      previous=100, open=100, high=102, low=99, close=101)


def bars(*missing):
    """09:05부터 10:00까지의 봉. missing은 빼려는 봉의 마감 분이다."""
    return {OPENED + timedelta(minutes=m): 101 for m in range(5, 65, 5) if m not in missing}


@pytest.mark.parametrize(("missing", "observed"), [
    ((), 60),
    ((55, 60), 50),
    ((35, 40, 45, 50, 55, 60), 30),
])
def test_missing_tail_uses_observed_bars(missing, observed):
    """끝부분이 30분 이내로 비면 마지막 관측 봉까지 판정하고 그 시각을 남긴다."""
    result = price_action(BENCHMARK, bars(*missing))

    assert result.pattern == "상승"
    assert result.observed_until == OPENED + timedelta(minutes=observed)
    assert result.segments[-1].end == result.observed_until


@pytest.mark.parametrize("missing", [(20,), (50,), (30, 35, 40, 45, 50, 55, 60)])
def test_gap_or_long_tail_is_not_judged(missing):
    """중간이 비었거나 끝이 30분 넘게 비면 장중 유형을 판정하지 않는다."""
    result = price_action(BENCHMARK, bars(*missing))

    assert result.pattern is None
    assert result.observed_until is None
    assert result.missing_reason
