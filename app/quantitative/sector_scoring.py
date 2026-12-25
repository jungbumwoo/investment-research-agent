from fractions import Fraction

from app.domain.market import SectorPrices, SectorRank


def rank_sectors(prices: list[SectorPrices]) -> list[SectorRank]:
    # 정수 종가로부터 얻은 분수를 유지해 동점 판정에 반올림 오차가 섞이지 않게 한다.
    scores = []
    for price in prices:
        short = Fraction(price.close - price.close_5d_ago, price.close_5d_ago) * 100
        long = Fraction(price.close - price.close_20d_ago, price.close_20d_ago) * 100
        score = (2 * short + 3 * long) / 5
        scores.append((score, price.sector, short, long))

    rankings = []
    previous = None
    for position, (score, sector, short, long) in enumerate(
        sorted(scores, key=lambda item: (-item[0], item[1])), start=1
    ):
        if score != previous:
            rank = position
            previous = score
        rankings.append(SectorRank(
            sector=sector, rank=rank, return_5d_pct=float(round(short, 2)),
            return_20d_pct=float(round(long, 2)), score=float(round(score, 2)),
        ))
    return rankings
