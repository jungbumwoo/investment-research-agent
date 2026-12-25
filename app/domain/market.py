from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Market = Literal["US", "KR"]


class SectorPrices(BaseModel):
    sector: str
    close_20d_ago: float = Field(gt=0)
    close_5d_ago: float = Field(gt=0)
    close: float = Field(gt=0)
    relative_daily_pp: dict[str, float] = Field(default_factory=dict)
    # 1M~12M 전 종가 대비 수익률. 이력이 없는 기간은 None이고 과거 보고서에는 항목이 없다.
    returns_pct: dict[str, float | None] = Field(default_factory=dict)


class MarketInputs(BaseModel):
    prices: list[SectorPrices]
    macro: str
    news: str
    source_ids: dict[str, str]


class Commentary(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    summary: str = Field(min_length=1, max_length=600)
    source_id: str


class MarketFindings(BaseModel):
    inputs: MarketInputs
    sector: Commentary
    macro: Commentary
    sentiment: Commentary
    # 3M, 6M, 9M, 12M 수익률이 모두 양수인 섹터
    momentum_sectors: list[str] = Field(default_factory=list)
