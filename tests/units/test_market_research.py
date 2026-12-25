from datetime import UTC, date, datetime, timedelta

import pytest

from app.config import settings
from app.domain.research import Benchmark
from app.llm.market import configuration, route
from app.providers.market_data import (
    Evidence, MarketError, breadth, contributions, session, trading_day,
)
from app.quantitative.price_action import price_action


@pytest.mark.parametrize(
    "prices, pattern, turning",
    [
        ([100, 100, 100.1], "보합", None),
        ([100, 100.2, 101], "상승", None),
        ([100, 99.9, 99], "하락", None),
        ([100, 99, 100], "내리다 오름", 1),
        ([100, 101, 100], "오르다 내림", 1),
        ([100, 99, 99, 100], "내리다 오름", 1),
        ([100, 99, 101, 99, 100], "내리다 오름", 1),
        ([100, None, 99], None, None),
    ],
)
def test_session_pattern(prices, pattern, turning):
    """장중 경로에 따라 두 반전과 보합 경계 및 결측을 구별하고 동점이면 이른 시각을 고른다."""
    # Given
    opened = datetime(2025, 1, 3, 14, 30, tzinfo=UTC)
    times = [opened + timedelta(minutes=i * 5) for i in range(len(prices))]
    b = Benchmark(symbol="index", opened=opened, closed=times[-1], previous=98,
                  open=100, high=102, low=98, close=prices[-1])
    bars = dict(zip(times[1:], prices[1:]))

    # When
    result = price_action(b, bars)

    # Then
    assert result.daily == "상승"
    assert result.pattern == pattern
    assert result.turning_at == (times[turning] if turning else None)
    assert result.multiple_reversals == (len(prices) == 5)
    assert bool(result.missing_reason) == (pattern is None)


def test_half_day_and_holiday():
    """미국 조기 폐장 직전엔 직전 거래일을 선택하고 폐장 후와 휴장일엔 확정된 단축장을 고른다."""
    # Given
    day = date(2025, 7, 3)
    _, close = session("US", day)

    # When
    before = trading_day("US", None, close - timedelta(seconds=1))
    after = trading_day("US", None, close)
    holiday = trading_day("US", date(2025, 7, 4), close + timedelta(days=1))

    # Then
    assert close.hour == 13
    assert before == date(2025, 7, 2)
    assert after == holiday == day


def test_market_breadth_and_contribution():
    """비중과 신규 종목의 이력을 반영해 기여도와 시장 폭 지표별 분모를 구한다."""
    # Given
    members = [
        {"symbol": "A", "sector": "tech", "periods": {"daily": {"weight": 0.6, "start": 100, "end": 105}},
         "closes": [100] * 199 + [105], "full_52w": True, "high": 106, "high_52w": 105,
         "low": 99, "low_52w": 95},
        {"symbol": "B", "sector": "tech", "periods": {"daily": {"weight": 0.4, "start": 100, "end": 98}},
         "closes": [100, 98]},
    ]

    # When
    scores = contributions(members, ["daily"])
    stats = breadth(members)

    # Then
    assert scores["daily"]["contribution_pp"]["tech"] == pytest.approx(2.2)
    assert stats["ratio"] == 1
    assert stats["excluded_52w"] == stats["highs"] == 1
    assert stats["ma200"] == {"eligible": 1, "above_pct": 100}


def test_after_hours_is_excluded():
    """공개 시각이 마감보다 늦으면 장중에 관측한 자료도 검색 근거에서 제외한다."""
    # Given
    start, end = session("KR", date(2025, 1, 3))
    book = Evidence("macro")
    query = book.search("news", "금리", start, end)

    # When
    book.add(query, "id", start, {}, end + timedelta(seconds=1))

    # Then
    assert not book.sources
    assert not query.found


@pytest.mark.parametrize("value,tier", [(0, "medium"), (0.6999, "medium"), (0.7, "high"), (0.9999, "high")])
def test_evaluation_threshold(monkeypatch, value, tier):
    """난수가 0.7에 도달하면 최종 평가 모델이 중급에서 고급으로 바뀐다."""
    # Given
    monkeypatch.setattr("app.llm.market.random.random", lambda: value)
    models = {"medium": "gpt-mid", "high": "gpt-top"}

    # When
    selected = route(models)

    # Then
    assert selected["tier"] == tier
    assert selected["model_id"] == models[tier]


def test_reject_same_manufacturer(market_http, monkeypatch):
    """반론 모델이 OpenAI 제품이면 첫 호출 전에 설정 오류로 중단한다."""
    # Given
    config = settings()
    config.models["counter"] = "gpt-counter"
    monkeypatch.setattr("app.llm.market.settings", lambda: config)

    # When
    with pytest.raises(MarketError) as error:
        configuration()

    # Then
    assert "counter" in str(error.value)


def test_yaml_configuration(tmp_path, market_http, monkeypatch):
    """로컬 DB 주소와 네 모델 ID를 설정 파일에서 읽고 두 인증 키는 환경에서 확인한다."""
    # Given
    from app.config import database_url

    path = tmp_path / "settings.yaml"
    path.write_text(
        "database_url: sqlite:///local.db\n"
        "models:\n"
        "  low: gpt-small\n"
        "  medium: gpt-standard\n"
        "  high: gpt-large\n"
        "  counter: claude-review\n"
        "counter_max_tokens: 1000\n"
        "counter_timeout_seconds: 30\n"
    )
    monkeypatch.setattr("app.config.SETTINGS_FILE", path)
    monkeypatch.delenv("DATABASE_URL", raising=False)

    # When
    url = database_url()
    models = configuration()

    # Then
    assert url == "sqlite:///local.db"
    assert models == {"low": "gpt-small", "medium": "gpt-standard", "high": "gpt-large",
                      "counter": "claude-review"}
