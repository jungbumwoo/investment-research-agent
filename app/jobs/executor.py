import logging
from uuid import UUID

from app.jobs.samples import SAMPLES
from app.repositories.analysis import ResearchRepository

logger = logging.getLogger(__name__)


class SampleExecutor:
    def __init__(self, repository: ResearchRepository) -> None:
        self.repository = repository

    def submit(self, analysis_id: UUID) -> None:
        analysis = self.repository.claim(analysis_id)
        if analysis is None:
            return
        try:
            result = SAMPLES[analysis.market].model_copy(update={"symbol": analysis.symbol})
        except Exception:
            logger.exception("Sample analysis %s failed", analysis_id)
            self.repository.finish(analysis_id, result=None, error="sample_analysis_failed")
            return
        self.repository.finish(analysis_id, result=result, error=None)
