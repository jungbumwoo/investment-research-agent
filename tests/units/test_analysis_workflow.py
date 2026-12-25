from datetime import date, datetime
from uuid import uuid4

import pytest

from app.domain.analysis import AnalysisDetail
from app.jobs.samples import SAMPLES
from app.workflows.analysis_workflow import market_analysis, stock_analysis


@pytest.mark.usefixtures("market_http")
@pytest.mark.parametrize(
    ("node", "kind", "market", "symbol", "expected_node"),
    [
        (market_analysis, "market", "US", None, "market_analysis"),
        (market_analysis, "market", "KR", None, "market_analysis"),
        (stock_analysis, "stock", "US", "AAPL", "stock_analysis"),
        (stock_analysis, "stock", "KR", "005930", "stock_analysis"),
    ],
)
def test_analysis_node_report(
        node,
        kind,
        market,
        symbol,
        expected_node):
    """시장·종목 노드는 원본 샘플을 보존하고 요청한 심볼과 실행 노드를 새 보고서에 기록한다."""
    # Given
    analysis = AnalysisDetail(
        id=uuid4(),
        kind=kind,
        market=market,
        symbol=symbol,
        as_of=date(2025, 1, 3),
        created_at=datetime(2025, 1, 3, 18, 0),
        status="running",
        verification_status="not_checked",
        result=None,
        error=None,
    )
    original = SAMPLES[market].model_copy(deep=True)

    # When
    report = node({"analysis": analysis})["result"]

    # Then
    assert report.market == market
    assert report.symbol == symbol
    assert report.workflow_node == expected_node
    assert SAMPLES[market] == original
