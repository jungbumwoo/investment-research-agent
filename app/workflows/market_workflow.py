from collections.abc import Callable
from datetime import date
from typing import NotRequired, TypedDict

from langgraph.graph import END, START, StateGraph

from app.analysts.market import ANALYSTS, Result, analyze, challenge, classify, evaluate
from app.domain.analysis import Market, MarketReport
from app.domain.market import Commentary, MarketFindings, MarketInputs
from app.domain.research import ModelRun
from app.llm.market import configuration, route
from app.providers.market_data import MarketError, Observation, ZONES, observe, trading_day
from app.quantitative.sector_scoring import rank_sectors


class MarketState(TypedDict):
    market: Market
    day: date
    models: dict[str, str]
    reserve: Callable
    observation: NotRequired[Observation]
    price_run: NotRequired[ModelRun]
    sector: NotRequired[Result]
    macro: NotRequired[Result]
    sentiment: NotRequired[Result]
    counter: NotRequired[Result]
    result: NotRequired[MarketReport]


def observe_price(state: MarketState):
    try:
        obs = observe(state["market"], state["day"])
    except MarketError:
        raise
    except Exception:
        raise MarketError("price_data_failed") from None
    run = classify(obs, state["models"]["low"])
    return {"observation": obs, "price_run": run}


def analyst_node(node):
    def run(state: MarketState):
        try:
            return {node: analyze(node, state["observation"], state["models"]["medium"])}
        except MarketError:
            raise
        except Exception:
            raise MarketError(f"{node}_analysis_failed") from None
    return run


def hear_counter(state: MarketState):
    obs = state["observation"]
    claims = {key: state[key].output.model_dump(mode="json") for key in ANALYSTS}
    books = [obs.evidence, *(state[key].book for key in ANALYSTS)]
    return {"counter": challenge(obs, claims, books, state["models"]["counter"])}


def assess(state: MarketState):
    obs = state["observation"]
    counter = state["counter"]
    books = [obs.evidence, *(state[key].book for key in ANALYSTS), counter.book]
    hypotheses = {key: state[key].output for key in ANALYSTS}
    selection = state["reserve"](lambda: route(state["models"]))
    evaluation, run = evaluate(
        obs, {key: h.model_dump(mode="json") for key, h in hypotheses.items()},
        books, counter, selection,
    )
    sources = {uid: source for book in books for uid, source in book.sources.items()}
    searches = [s for book in books for s in book.searches]
    used = set(obs.evidence.sources)
    for item in [*hypotheses.values(), *counter.output.arguments, *evaluation.verdicts]:
        used.update(item.evidence)
    for search in searches:
        search.adopted = [key for key in search.found if key in used]
    source_ids = {key: h.evidence[0] for key, h in hypotheses.items()}
    prices = state["sector"].prices
    findings = MarketFindings(
        inputs=MarketInputs(prices=prices, macro=hypotheses["macro"].observation,
                            news=hypotheses["sentiment"].observation, source_ids=source_ids),
        rankings=rank_sectors(prices),
        **{key: Commentary(summary=h.summary, source_id=source_ids[key]) for key, h in hypotheses.items()},
    )
    runs = [state["price_run"], *(state[key].run for key in ANALYSTS), counter.run, run]
    return {"result": MarketReport(
        market=obs.market, symbol=None, trading_date=obs.closed.date(), timezone=ZONES[obs.market],
        currency="USD" if obs.market == "US" else "KRW", data_as_of=obs.closed,
        workflow_node="market_analysis", summary=evaluation.summary, findings=findings,
        benchmarks=obs.benchmarks, hypotheses=hypotheses,
        counterarguments=counter.output.arguments, evaluation=evaluation,
        searches=searches, sources=sources, model_runs=runs, routing_version=selection["version"],
        call_counts={
            "model": len(runs),
            "search": len(searches),
            "web_search": sum(s.action == "search" for s in searches),
        },
    )}


def build_market_workflow():
    graph = StateGraph(MarketState)
    graph.add_node("price", observe_price)
    graph.add_edge(START, "price")
    for node in ANALYSTS:
        graph.add_node("analyze_" + node, analyst_node(node))
        graph.add_edge("price", "analyze_" + node)
    graph.add_node("refute", hear_counter)
    graph.add_edge(["analyze_" + node for node in ANALYSTS], "refute")
    graph.add_node("evaluate", assess)
    graph.add_edge("refute", "evaluate")
    graph.add_edge("evaluate", END)
    return graph.compile()


market_workflow = build_market_workflow()


def run_market(market: Market, as_of: date | None = None, reserve=lambda choose: choose()) -> MarketReport:
    return market_workflow.invoke({
        "market": market, "day": trading_day(market, as_of), "models": configuration(),
        "reserve": reserve,
    })["result"]
