import os

import pytest

from app.workflows.market_workflow import run_market


@pytest.mark.skipif(
    os.getenv("RUN_LIVE_MARKET") != "1",
    reason="RUN_LIVE_MARKET=1 required",
)
def test_live_market_report():
    """미국 최신 마감일을 분석하면 실제 공급자의 모델 ID와 가설별 자료가 기록된다."""
    # Given
    market = "US"

    # When
    report = run_market(market)

    # Then
    assert len(report.model_runs) == 6
    assert report.model_runs[4].provider == "anthropic"
    assert all(run.actual_id for run in report.model_runs)
    for node, source_id in report.findings.inputs.source_ids.items():
        commentary = getattr(report.findings, node)
        assert commentary.summary
        assert commentary.source_id == source_id
        assert source_id in report.sources
