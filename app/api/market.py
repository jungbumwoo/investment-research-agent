from fastapi import APIRouter, HTTPException, Request

from app.domain.analysis import AnalysisDetail, Market, MarketReport

router = APIRouter(prefix="/v1")


@router.get("/market/latest")
def latest_market(market: Market, request: Request) -> AnalysisDetail:
    analysis = request.app.state.repository.latest_market(market)
    if analysis is None or not isinstance(analysis.result, MarketReport):
        raise HTTPException(404, "Market report not found")
    return analysis
