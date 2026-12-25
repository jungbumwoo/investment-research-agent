import logging
from datetime import UTC, datetime
from time import perf_counter_ns
from uuid import UUID

from app.providers.market_data import MarketError
from app.repositories.analysis import ResearchRepository
from app.workflows.analysis_workflow import build_analysis_workflow

logger = logging.getLogger(__name__)
TIMING_LOG = "analysis_id=%s status=%s queue_lag_ms=%.3f workflow_duration_ms=%.3f"


class AnalysisExecutor:
    def __init__(self, repository: ResearchRepository) -> None:
        self.repository = repository
        # FastAPI 시작 시 그래프를 한 번 컴파일하고 각 분석 요청에서 재사용한다.
        self.workflow = build_analysis_workflow()

    def submit(self, analysis_id: UUID) -> None:
        # 분석 제출 API가 202 응답을 보낸 뒤 BackgroundTasks가 이 메서드를 호출한다.
        # claim은 queued → running 전환에 성공한 호출에만 분석 정보를 반환해 중복 실행을 막는다.
        logger.info("analysis_id=%s status=submitting", analysis_id)
        analysis = self.repository.claim(analysis_id)
        if analysis is None:
            return
        claimed_at = datetime.now(UTC)
        created_at = analysis.created_at.replace(tzinfo=UTC)
        queue_lag_ms = (claimed_at - created_at).total_seconds() * 1000
        started_ns = perf_counter_ns()
        try:
            # LangGraph가 저장된 kind에 따라 시장 또는 종목 노드를 실행한다.
            result = self.workflow.invoke({"analysis": analysis, "repository": self.repository})["result"]
            if result is None:
                raise ValueError("Analysis workflow returned no report")
        except Exception as exc:
            workflow_duration_ms = (perf_counter_ns() - started_ns) / 1_000_000
            logger.exception(TIMING_LOG, analysis_id, "failed", queue_lag_ms, workflow_duration_ms)
            self.repository.finish(
                analysis_id, status="failed", result=None,
                error=str(exc) if isinstance(exc, MarketError) else "analysis_failed",
            )
            return

        workflow_duration_ms = (perf_counter_ns() - started_ns) / 1_000_000
        logger.info(TIMING_LOG, analysis_id, "succeeded", queue_lag_ms, workflow_duration_ms)
        # 보고서를 받은 실행기가 성공을 결정하고, 저장소는 running인 작업만 갱신한다.
        self.repository.finish(analysis_id, status="succeeded", result=result, error=None)
