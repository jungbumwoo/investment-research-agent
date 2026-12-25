import os
from datetime import date

import pytest

from app.workflows.market_workflow import run_market


@pytest.mark.skipif(
    os.getenv("RUN_LIVE_MARKET") != "1" or not os.getenv("OPENAI_API_KEY"),
    reason="RUN_LIVE_MARKET=1 and OPENAI_API_KEY required",
)
def test_openai_market_report(monkeypatch):
    """미국 샘플 한 건으로 세 노드의 실제 OpenAI 응답과 출처 ID를 검증한다."""
    # Given
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("LLM_MODEL", "gpt-4.1-mini")

    # When
    report = run_market("US", date(2025, 1, 3))

    # Then
    for node, source_id in report.findings.inputs.source_ids.items():
        commentary = getattr(report.findings, node)
        assert commentary.summary
        assert commentary.source_id == source_id
