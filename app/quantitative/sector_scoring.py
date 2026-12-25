from fractions import Fraction

from app.domain.market import SectorPrices, SectorRank


def rank_sectors(prices: list[SectorPrices]) -> list[SectorRank]:
    # 십진 종가로부터 얻은 분수를 유지해 동점 판정에 반올림 오차가 섞이지 않게 한다.
    scores = []
    for price in prices:
        close = Fraction(str(price.close))
        short = (close / Fraction(str(price.close_5d_ago)) - 1) * 100
        long = (close / Fraction(str(price.close_20d_ago)) - 1) * 100
        score = (2 * short + 3 * long) / 5
        scores.append((score, price, short, long))

    rankings = []
    previous = None
    for position, (score, price, short, long) in enumerate(
        sorted(scores, key=lambda item: (-item[0], item[1].sector)), start=1
    ):
        if score != previous:
            rank = position
            previous = score
        rankings.append(SectorRank(
            sector=price.sector, rank=rank, relative_daily_pp=price.relative_daily_pp,
            return_5d_pct=float(round(short, 2)),
            return_20d_pct=float(round(long, 2)), score=float(round(score, 2)),
        ))
    return rankings
