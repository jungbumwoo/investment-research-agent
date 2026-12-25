from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.research import BenchmarkReport, Counter, Evaluation, Hypothesis, ModelRun, Search, Source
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


class ReportBase(BaseModel):
    market: Market
    trading_date: date
    timezone: str
    currency: Literal["USD", "KRW"]
    data_as_of: datetime
    summary: str


class StockReport(ReportBase):
    symbol: str
    workflow_node: Literal["stock_analysis"]


class MarketReport(ReportBase):
    symbol: None
    workflow_node: Literal["market_analysis"]
    findings: MarketFindings
    benchmarks: dict[str, BenchmarkReport]
    hypotheses: dict[str, Hypothesis]
    counterarguments: list[Counter]
    evaluation: Evaluation
    searches: list[Search]
    sources: dict[str, Source]
    model_runs: list[ModelRun]
    routing_version: str
    call_counts: dict[str, int]


AnalysisReport = Annotated[MarketReport | StockReport, Field(discriminator="workflow_node")]


class AnalysisDetail(BaseModel):
    id: UUID
    kind: AnalysisKind
    market: Market
    symbol: str | None
    as_of: date
    created_at: datetime = Field(exclude=True)
    status: AnalysisStatus
    verification_status: VerificationStatus
    result: AnalysisReport | None
    error: str | None
