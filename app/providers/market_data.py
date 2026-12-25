from datetime import date

from app.domain.analysis import Market
from app.domain.market import MarketInputs, SectorPrices


# 가상 종가 세 값은 각각 20거래일 전, 5거래일 전, 해당 거래일을 나타낸다.
SNAPSHOTS = {
    "US": {
        date(2025, 1, 2): (
            (100, 105, 110), (100, 102, 102), (100, 98, 95),
            "정책금리 동결", "기술 기업의 신규 주문 증가",
        ),
        date(2025, 1, 3): (
            (100, 105, 112), (100, 102, 103), (100, 98, 94),
            "정책금리 동결, 제조업 지수 상승", "기술 기업의 수요 전망 개선",
        ),
    },
    "KR": {
        date(2025, 1, 3): (
            (100, 100, 105), (100, 100, 105), (100, 102, 99),
            "수출 증가율 상승", "반도체와 금융 업종에 매수세 유입",
        ),
        date(2025, 1, 6): (
            (100, 105, 106), (100, 105, 110), (100, 99, 98),
            "수출 증가율 상승, 원화 강세", "금융 업종 실적 기대 상승",
        ),
    },
}


def trading_day(market: Market, as_of: date | None) -> date:
    return max(day for day in SNAPSHOTS[market] if as_of is None or day <= as_of)


def market_inputs(market: Market, day: date) -> MarketInputs:
    *prices, macro, news = SNAPSHOTS[market][day]
    return MarketInputs(
        prices=[
            SectorPrices(sector=name, close_20d_ago=old, close_5d_ago=recent, close=close)
            for name, (old, recent, close) in zip(("기술", "금융", "에너지"), prices, strict=True)
        ],
        macro=macro,
        news=news,
        source_ids={
            node: f"sample-{market}-{day}-{node}" for node in ("sector", "macro", "sentiment")
        },
    )
