from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request

from app.domain.analysis import AnalysisDetail, AnalysisKind, AnalysisRequest, AnalysisSubmission
from app.jobs.samples import SAMPLES
from app.providers.market_data import trading_day

router = APIRouter(prefix="/v1/analyses")


def submit_analysis(
    request: Request,
    tasks: BackgroundTasks,
    body: AnalysisRequest,
    kind: AnalysisKind,
    symbol: str | None = None,
) -> AnalysisSubmission:
    sample = SAMPLES[body.market]
    if symbol is not None and symbol != sample.symbol:
        raise HTTPException(422, "Unknown symbol for the selected market")

    if kind == "market":
        try:
            day = trading_day(body.market, body.as_of)
        except ValueError:
            raise HTTPException(422, "No sample is available on or before as_of") from None
    else:
        day = sample.trading_date
        if body.as_of and body.as_of < day:
            raise HTTPException(422, "No sample is available on or before as_of")

    as_of = body.as_of or day
    analysis_id = request.app.state.repository.create(kind, body.market, symbol, as_of)
    tasks.add_task(request.app.state.executor.submit, analysis_id)
    return AnalysisSubmission(id=analysis_id)


@router.post("/market", status_code=202)
def submit_market(
    body: AnalysisRequest, request: Request, tasks: BackgroundTasks
) -> AnalysisSubmission:
    return submit_analysis(request, tasks, body, "market")


@router.post("/stocks/{symbol}", status_code=202)
def submit_stock(
    symbol: str, body: AnalysisRequest, request: Request, tasks: BackgroundTasks
) -> AnalysisSubmission:
    return submit_analysis(request, tasks, body, "stock", symbol)


@router.get("/{id}")
def get_analysis(id: str, request: Request) -> AnalysisDetail:
    try:
        analysis_id = UUID(id)
    except ValueError:
        raise HTTPException(404, "Analysis not found") from None

    analysis = request.app.state.repository.get(str(analysis_id))
    if analysis is None:
        raise HTTPException(404, "Analysis not found")
    return analysis
