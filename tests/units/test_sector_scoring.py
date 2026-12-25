from app.domain.market import SectorPrices
from app.quantitative.sector_scoring import rank_sectors


def test_return_weighting_and_competition_rank():
    """5일·20일 수익률에 40%·60%를 적용하고 공동 2위 다음에는 4위를 부여한다."""
    # Given
    prices = [
        SectorPrices(sector=name, close_20d_ago=old, close_5d_ago=recent, close=close)
        for name, old, recent, close in [
            ("A", 100, 120, 132), ("C", 100, 100, 105),
            ("B", 200, 200, 210), ("D", 100, 100, 90),
        ]
    ]

    # When
    ranks = rank_sectors(prices)

    # Then
    assert [(r.sector, r.rank, r.score) for r in ranks] == [
        ("A", 1, 23.2), ("B", 2, 5), ("C", 2, 5), ("D", 4, -10),
    ]
    assert ranks[0].return_5d_pct == 10
    assert ranks[0].return_20d_pct == 32


def test_rank_precedes_rounding():
    """표시 점수가 같아도 원점수가 더 높은 섹터가 앞선다."""
    # Given
    prices = [
        SectorPrices(sector=name, close_20d_ago=100000, close_5d_ago=100000, close=close)
        for name, close in [("A", 100001), ("B", 100002)]
    ]

    # When
    ranks = rank_sectors(prices)

    # Then
    assert [(r.sector, r.rank, r.score) for r in ranks] == [("B", 1, 0), ("A", 2, 0)]
