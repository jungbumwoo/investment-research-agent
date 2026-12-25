from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request

from app.domain.analysis import AnalysisDetail, AnalysisKind, AnalysisRequest, AnalysisSubmission
from app.analysts.stock import stock_bars
from app.providers.market_data import MarketError, trading_day

router = APIRouter(prefix="/v1/analyses")

STOCK_ERRORS = {
    "stock_unknown_symbol": (422, "Unknown symbol for the selected market"),
    "stock_missing_prices": (422, "No daily price is available on or before as_of"),
    "market_db_unavailable": (503, "Market database is unavailable"),
}


def submit_analysis(
    request: Request,
    tasks: BackgroundTasks,
    body: AnalysisRequest,
    kind: AnalysisKind,
    symbol: str | None = None,
) -> AnalysisSubmission:
    try:
        if kind == "market":
            day = trading_day(body.market, body.as_of)
        else:
            day = max(stock_bars(body.market, symbol, body.as_of))
    except ValueError:
        raise HTTPException(422, "No completed session on or before as_of") from None
    except MarketError as exc:
        status, detail = STOCK_ERRORS[str(exc)]
        raise HTTPException(status, detail) from None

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
