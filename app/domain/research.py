from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Tier = Literal["low", "medium", "high"]
Direction = Literal["상승", "하락", "보합"]
Pattern = Literal["상승", "하락", "보합", "내리다 오름", "오르다 내림"]


class Benchmark(BaseModel):
    symbol: str
    opened: datetime
    closed: datetime
    previous: float = Field(gt=0)
    open: float = Field(gt=0)
    high: float = Field(gt=0)
    low: float = Field(gt=0)
    close: float = Field(gt=0)
    adjustment: str = "unadjusted"
    interval: str = "5m"


class Segment(BaseModel):
    start: datetime
    end: datetime
    return_pct: float


class PriceAction(BaseModel):
    daily: Direction
    daily_pct: float
    gap_pct: float
    intraday_pct: float
    pattern: Pattern | None
    turning_at: datetime | None
    multiple_reversals: bool
    segments: list[Segment]
    missing_reason: str | None
    # 장중 판정에 사용한 마지막 봉의 시각. 과거에 저장한 보고서에는 없다.
    observed_until: datetime | None = None
    flat_pct: float = 0.1
    reversal_pct: float = 0.3
    rule_version: str = "v1"
    rationale: str = ""


class BenchmarkReport(Benchmark):
    name: str
    price_action: PriceAction


class Source(BaseModel):
    id: str
    publisher: str
    key: str
    observed_at: datetime
    published_at: datetime
    facts: dict


class WebResult(BaseModel):
    url: str
    title: str | None = None
    summary: str | None = None
    published_at: datetime | None = None
    source_id: str | None = None
    excluded: str | None = None


class Search(BaseModel):
    analyst: str
    query: str | None
    purpose: str | None = None
    results: list[WebResult] = Field(default_factory=list)
    queries: list[str] = Field(default_factory=list)
    action: str | None = None
    tool_id: str | None = None
    dataset: str
    start: datetime
    end: datetime
    queried_at: datetime
    found: list[str]
    adopted: list[str] = Field(default_factory=list)
    error: str | None = None


class Response(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_min_length=1)


class WebCitation(Response):
    url: str
    summary: str = Field(max_length=500)


class ResearchAnswer(Response):
    purpose: str
    citations: list[WebCitation] = Field(max_length=5)
    analysis: dict


class Classification(Response):
    daily: Direction
    pattern: Pattern | None
    turning_at: datetime | None
    segments: list[Segment]
    rationale: str


class Classifications(Response):
    benchmarks: dict[str, Classification]


class Hypothesis(Response):
    segment: str
    observation: str
    summary: str = Field(max_length=600)
    evidence: list[str] = Field(min_length=1)
    limitation: str


class Counter(Response):
    target: str
    evidence: list[str]
    alternative: str
    impact: str
    opinion: str


class Review(Response):
    arguments: list[Counter]


class Verdict(Response):
    target: str
    decision: Literal["채택", "유보", "기각"]
    reason: str
    evidence: list[str] = Field(min_length=1)


class Evaluation(Response):
    verdicts: list[Verdict]
    summary: str
    uncertainty: str


class ModelRun(BaseModel):
    node: str
    provider: Literal["openai", "anthropic"]
    tier: Tier | None
    model_id: str
    actual_id: str
    prompt_version: str = "v2"
