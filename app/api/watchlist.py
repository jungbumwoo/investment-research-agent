from fastapi import APIRouter, Request

from app.domain.analysis import WatchlistItem

router = APIRouter(prefix="/v1/watchlist")


@router.get("")
def get_watchlist(request: Request) -> list[WatchlistItem]:
    return request.app.state.repository.list_watchlist()
