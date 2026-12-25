from typing import NotRequired, TypedDict

from langgraph.graph import END, START, StateGraph

from app.domain.analysis import AnalysisDetail, AnalysisKind, AnalysisReport, MarketReport, StockReport
from app.repositories.analysis import ResearchRepository
from app.jobs.samples import SAMPLES
from app.workflows.market_workflow import run_market


class AnalysisState(TypedDict):
    analysis: AnalysisDetail
    repository: NotRequired[ResearchRepository]
    result: NotRequired[AnalysisReport]


def market_analysis(state: AnalysisState) -> dict[str, MarketReport]:
    analysis = state["analysis"]
    repository = state.get("repository")

    def reserve(choose):
        return repository.reserve_evaluation(analysis.id, choose) if repository else choose()

    return {"result": run_market(analysis.market, analysis.as_of, reserve)}


def stock_analysis(state: AnalysisState) -> dict[str, StockReport]:
    analysis = state["analysis"]
    return {"result": SAMPLES[analysis.market].model_copy()}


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
