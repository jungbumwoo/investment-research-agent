import logging
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from uuid import uuid4

import pytest

from app.jobs.executor import SampleExecutor
from app.jobs.samples import SAMPLES
from app.repositories.analysis import ResearchRepository


@pytest.mark.parametrize(
    ("result", "exception", "expected_status", "expected_error"),
    [
        (SAMPLES["US"], None, "succeeded", None),
        (None, None, "failed", "analysis_failed"),
        (None, RuntimeError("node failure"), "failed", "analysis_failed"),
    ],
    ids=["report", "missing-report", "node-exception"],
)
def test_executor_decides_final_status(
    result, exception, expected_status, expected_error, caplog, monkeypatch
):
    """실행기는 보고서와 예외에 따라 종료 상태를 결정하고 실행기 UTC 시각으로 대기 시간을 측정한다."""
    # Given
    analysis_id = uuid4()
    repository = Mock(spec=ResearchRepository)
    analysis = repository.claim.return_value
    analysis.created_at = datetime(2026, 12, 25, 0, 0)
    clock = Mock()
    clock.now.return_value = analysis.created_at.replace(tzinfo=UTC) + timedelta(milliseconds=1250.5)
    monkeypatch.setattr("app.jobs.executor.datetime", clock)
    executor = SampleExecutor(repository)
    executor.workflow.invoke = Mock(return_value={"result": result}, side_effect=exception)
    monkeypatch.setattr("app.jobs.executor.perf_counter_ns", Mock(side_effect=[0, 12_345_000]))
    caplog.set_level(logging.INFO, logger="app.jobs.executor")

    # When
    executor.submit(analysis_id)

    # Then
    clock.now.assert_called_once_with(UTC)
    repository.finish.assert_called_once_with(
        analysis_id, status=expected_status, result=result, error=expected_error
    )
    assert caplog.messages == [
        f"analysis_id={analysis_id} status=submitting",
        f"analysis_id={analysis_id} status={expected_status} "
        "queue_lag_ms=1250.500 workflow_duration_ms=12.345"
    ]


def test_unclaimed_analysis_skips_timing(caplog):
    """작업을 선점하지 못하면 워크플로를 실행하지 않고 제출 로그만 남긴다."""
    # Given
    repository = Mock(spec=ResearchRepository)
    repository.claim.return_value = None
    executor = SampleExecutor(repository)
    executor.workflow.invoke = Mock()
    caplog.set_level(logging.INFO, logger="app.jobs.executor")

    analysis_id = uuid4()

    # When
    executor.submit(analysis_id)

    # Then
    executor.workflow.invoke.assert_not_called()
    repository.finish.assert_not_called()
    assert caplog.messages == [f"analysis_id={analysis_id} status=submitting"]
