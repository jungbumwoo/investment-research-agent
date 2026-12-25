from typing import NotRequired, TypedDict

from langgraph.graph import END, START, StateGraph

from app.domain.analysis import AnalysisDetail, AnalysisKind, SampleReport
from app.jobs.samples import SAMPLES


class AnalysisState(TypedDict):
    analysis: AnalysisDetail
    result: NotRequired[SampleReport]


def market_analysis(state: AnalysisState) -> dict[str, SampleReport]:
    sample = SAMPLES[state["analysis"].market]
    return {
        "result": sample.model_copy(update={"symbol": None, "workflow_node": "market_analysis"})
    }


def stock_analysis(state: AnalysisState) -> dict[str, SampleReport]:
    analysis = state["analysis"]
    sample = SAMPLES[analysis.market]
    return {
        "result": sample.model_copy(
            update={"symbol": analysis.symbol, "workflow_node": "stock_analysis"}
        )
    }


def analysis_kind(state: AnalysisState) -> AnalysisKind:
    return state["analysis"].kind


def build_analysis_workflow():
    graph = StateGraph(AnalysisState)
    graph.add_node("market_analysis", market_analysis)
    graph.add_node("stock_analysis", stock_analysis)
    graph.add_conditional_edges(
        START, analysis_kind, {"market": "market_analysis", "stock": "stock_analysis"}
    )
    graph.add_edge("market_analysis", END)
    graph.add_edge("stock_analysis", END)
    return graph.compile()
