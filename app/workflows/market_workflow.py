from datetime import date, datetime
from typing import NotRequired, TypedDict

from langgraph.graph import END, START, StateGraph

from app.analysts.market import interpret
from app.domain.analysis import Market, MarketReport
from app.domain.market import Commentary, MarketFindings, MarketInputs, SectorRank
from app.jobs.samples import SAMPLES
from app.providers.market_data import market_inputs, trading_day
from app.quantitative.sector_scoring import rank_sectors


class MarketState(TypedDict):
    market: Market
    day: date
    inputs: MarketInputs
    rankings: list[SectorRank]
    sector: NotRequired[Commentary]
    macro: NotRequired[Commentary]
    sentiment: NotRequired[Commentary]
    result: NotRequired[MarketReport]


def analyze_sector(state: MarketState):
    ranks = state["rankings"]
    data = "\n".join(rank.model_dump_json() for rank in ranks)
    leaders = "·".join(rank.sector for rank in ranks if rank.rank == 1)
    return {"sector": interpret(
        "sector", state["market"], state["day"], state["inputs"].source_ids["sector"],
        data, f"{leaders} 섹터가 가중 수익률 기준 선두입니다.",
    )}


def analyze_macro(state: MarketState):
    inputs = state["inputs"]
    return {"macro": interpret(
        "macro", state["market"], state["day"], inputs.source_ids["macro"],
        inputs.macro, f"거시지표에서 {inputs.macro} 흐름이 관찰됩니다.",
    )}


def analyze_sentiment(state: MarketState):
    inputs = state["inputs"]
    return {"sentiment": interpret(
        "sentiment", state["market"], state["day"], inputs.source_ids["sentiment"],
        inputs.news, f"{inputs.news} 소식으로 투자 심리가 개선됐습니다.",
    )}


def merge_report(state: MarketState):
    sample = SAMPLES[state["market"]]
    findings = MarketFindings.model_validate(state)
    report = MarketReport(
        market=sample.market, symbol=None, trading_date=state["day"],
        timezone=sample.timezone, currency=sample.currency,
        data_as_of=datetime.combine(state["day"], sample.data_as_of.timetz()),
        workflow_node="market_analysis", findings=findings,
        summary=" ".join([findings.sector.summary, findings.macro.summary, findings.sentiment.summary]),
    )
    return {"result": report}


def build_market_workflow():
    graph = StateGraph(MarketState)
    nodes = [analyze_sector, analyze_macro, analyze_sentiment]
    for node in nodes:
        graph.add_node(node.__name__, node)
        graph.add_edge(START, node.__name__)
    graph.add_node("merge_report", merge_report)
    graph.add_edge([node.__name__ for node in nodes], "merge_report")
    graph.add_edge("merge_report", END)
    return graph.compile()


market_workflow = build_market_workflow()


def run_market(market: Market, as_of: date) -> MarketReport:
    day = trading_day(market, as_of)
    inputs = market_inputs(market, day)
    return market_workflow.invoke({
        "market": market, "day": day, "inputs": inputs,
        "rankings": rank_sectors(inputs.prices),
    })["result"]
