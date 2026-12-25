from dataclasses import dataclass, field
from datetime import datetime, timedelta

from app.domain.market import SectorPrices
from app.domain.research import Classifications, Evaluation, Hypothesis, ModelRun, Review
from app.llm.market import invoke
from app.prompts.market import COMMON, COUNTER, FINAL, PRICE, TASKS
from app.providers.market_data import (
    Evidence, MarketError, Observation, macro_data, sector_data, sentiment_data, turnover,
)

ANALYSTS = ("sector", "macro", "sentiment")


@dataclass
class Result:
    output: Hypothesis | Review | Evaluation
    run: ModelRun
    book: Evidence
    prices: list[SectorPrices] = field(default_factory=list)


def context(obs: Observation):
    return {
        "market": obs.market,
        "benchmarks": {symbol: b.model_dump(mode="json") for symbol, b in obs.benchmarks.items()},
        "segments": {key: segment.model_dump(mode="json") for key, segment in obs.segments().items()},
    }


def documents(*books):
    return {k: v.model_dump(mode="json") for book in books for k, v in book.sources.items()}


def cite(node, ids, sources, obs, key):
    start, end = evidence_window(node, obs, key)
    for uid in ids:
        source = sources.get(uid)
        if source is None or not start <= datetime.fromisoformat(source["observed_at"]) <= end:
            raise MarketError(f"{node}_invalid_source")
        # 두 기준이 같은 시각에 끝나도 상대수익률의 비교 구간은 다를 수 있다.
        segment = source["facts"].get("segment")
        if key != "daily" and segment and segment != key:
            raise MarketError(f"{node}_invalid_source")


def classify(obs: Observation, model):
    output, run = invoke("price", "low", model, Classifications, PRICE, context(obs))
    if output.benchmarks.keys() != obs.benchmarks.keys():
        raise MarketError("price_rule_mismatch")
    for symbol, benchmark in obs.benchmarks.items():
        action = benchmark.price_action
        prediction = output.benchmarks[symbol]
        for name in ("daily", "pattern", "turning_at", "segments"):
            if getattr(prediction, name) != getattr(action, name):
                raise MarketError("price_rule_mismatch")
        action.rationale = prediction.rationale
    return run


def evidence_window(node, obs, key):
    if key == "daily":
        return obs.closed - timedelta(days=90), obs.closed
    segment = obs.segments().get(key)
    if segment is None:
        raise MarketError(f"{node}_invalid_segment")
    return segment.start, segment.end


def analyze(node, obs, model):
    book = Evidence(node)
    prices = []
    if node == "sector":
        prices = sector_data(book, obs)
    elif node == "macro":
        macro_data(book, obs)
    else:
        sentiment_data(book, obs)
        for benchmark in obs.benchmarks.values():
            turnover(book, obs.market, benchmark)
    data = context(obs)
    data["sources"] = documents(obs.evidence, book)
    data["queries"] = [s.model_dump(mode="json") for s in book.searches]
    output, run = invoke(node, "medium", model, Hypothesis, TASKS[node] + COMMON, data, book=book, cutoff=obs.closed)
    data["sources"].update(documents(book))
    cite(node, output.evidence, data["sources"], obs, output.segment)
    return Result(output, run, book, prices)


def validate_targets(node, items, hypotheses, sources, obs):
    if sorted(item.target for item in items) != sorted(hypotheses):
        raise MarketError(f"{node}_invalid_targets")
    for item in items:
        key = hypotheses[item.target]["segment"]
        cite(node, item.evidence, sources, obs, key)


def challenge(obs, hypotheses, books, model):
    book = Evidence("counter")
    data = context(obs)
    data.update(hypotheses=hypotheses, sources=documents(*books))
    output, run = invoke("counter", None, model, Review, COUNTER, data, book=book, cutoff=obs.closed)
    data["sources"].update(documents(book))
    validate_targets("counter", output.arguments, hypotheses, data["sources"], obs)
    for item in output.arguments:
        if set(item.evidence) & set(hypotheses[item.target]["evidence"]):
            raise MarketError("counter_reused_support")
    return Result(output, run, book)


def evaluate(obs, hypotheses, books, counter, selection):
    data = context(obs)
    data.update(hypotheses=hypotheses, sources=documents(*books),
                searches=[s.model_dump(mode="json", exclude={"results"})
                          for book in books for s in book.searches if s.action],
                counter=counter.output.model_dump(mode="json"))
    output, run = invoke("evaluation", selection["tier"], selection["model_id"], Evaluation, FINAL, data)
    validate_targets("evaluation", output.verdicts, hypotheses, data["sources"], obs)
    for item in output.verdicts:
        support = set(hypotheses[item.target]["evidence"])
        if item.decision == "채택" and support.issubset(obs.evidence.sources):
            raise MarketError("evaluation_insufficient_support")
        if not support.intersection(item.evidence):
            raise MarketError("evaluation_missing_support")
        rebuttal = next(arg for arg in counter.output.arguments if arg.target == item.target)
        if rebuttal.evidence and not set(item.evidence).intersection(rebuttal.evidence):
            raise MarketError("evaluation_missing_counter")
    return output, run
