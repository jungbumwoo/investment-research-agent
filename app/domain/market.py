from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Market = Literal["US", "KR"]


class SectorPrices(BaseModel):
    sector: str
    close_20d_ago: float = Field(gt=0)
    close_5d_ago: float = Field(gt=0)
    close: float = Field(gt=0)
    relative_daily_pp: dict[str, float] = Field(default_factory=dict)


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
