from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.market import Market, MarketFindings

AnalysisKind = Literal["market", "stock"]
AnalysisStatus = Literal["queued", "running", "succeeded", "failed"]
VerificationStatus = Literal["not_checked", "passed", "failed"]


class AnalysisRequest(BaseModel):
    market: Market
    as_of: date | None = None


class AnalysisSubmission(BaseModel):
    id: UUID


class WatchlistItem(BaseModel):
    market: Market
    symbol: str


class SampleReport(BaseModel):
    market: Market
    symbol: str | None
    trading_date: date
    timezone: str
    currency: Literal["USD", "KRW"]
    data_as_of: datetime
    summary: str
    workflow_node: Literal["market_analysis", "stock_analysis"] | None = None


class MarketReport(SampleReport):
    findings: MarketFindings


class AnalysisDetail(BaseModel):
    id: UUID
    kind: AnalysisKind
    market: Market
    symbol: str | None
    as_of: date
    created_at: datetime = Field(exclude=True)
    status: AnalysisStatus
    verification_status: VerificationStatus
    result: MarketReport | SampleReport | None
    error: str | None
