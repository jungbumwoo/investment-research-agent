import logging
from uuid import UUID

from app.repositories.analysis import ResearchRepository
from app.workflows.analysis_workflow import build_analysis_workflow

logger = logging.getLogger(__name__)


class SampleExecutor:
    def __init__(self, repository: ResearchRepository) -> None:
        self.repository = repository
        self.workflow = build_analysis_workflow()

    def submit(self, analysis_id: UUID) -> None:
        analysis = self.repository.claim(analysis_id)
        if analysis is None:
            return
        try:
            result = self.workflow.invoke({"analysis": analysis})["result"]
        except Exception:
            logger.exception("Sample analysis %s failed", analysis_id)
            self.repository.finish(analysis_id, result=None, error="sample_analysis_failed")
            return
        self.repository.finish(analysis_id, result=result, error=None)
