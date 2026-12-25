"""저장된 분석 결과를 HTML로 보여준다. 값을 다시 계산하거나 저장하지 않는다."""

import logging
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from app.web import filters

WEB_DIR = Path(__file__).parent
STATIC_DIR = WEB_DIR / "static"
logger = logging.getLogger(__name__)
ANALYST_LABELS = {"sector": "섹터", "macro": "매크로", "sentiment": "심리", "price": "가격", "counter": "반론"}

# ^GSPC는 과거에 저장한 미국 보고서의 벤치마크다.
BENCHMARK_ORDER = {"US": ("SPY", "^GSPC", "QQQ"), "KR": ("^KS11", "^KQ11")}

templates = Jinja2Templates(directory=WEB_DIR / "templates")
templates.env.filters.update(
    localtime=filters.localtime, pct=filters.pct, pp=filters.pp, price=filters.price,
    linkify=filters.linkify, ordered=filters.ordered, safe_url=filters.safe_url, fact=filters.fact,
)
templates.env.globals.update(
    analyst_labels=ANALYST_LABELS, benchmark_order=BENCHMARK_ORDER, fact_labels=filters.FACT_LABELS,
    status_labels=filters.STATUS_LABELS,
)

router = APIRouter()


@router.get("/analyses/{id}", response_class=HTMLResponse, include_in_schema=False)
def analysis_page(id: str, request: Request):
    try:
        analysis_id = str(UUID(id))
    except ValueError:
        return templates.TemplateResponse(request, "not_found.html", status_code=404)
    try:
        analysis = request.app.state.repository.get(analysis_id)
    except ValidationError as exc:
        logger.warning("analysis_id=%s stored report does not match schema errors=%d",
                       analysis_id, exc.error_count())
        return templates.TemplateResponse(request, "unreadable.html", status_code=422)
    if analysis is None:
        return templates.TemplateResponse(request, "not_found.html", status_code=404)
    return templates.TemplateResponse(request, "analysis.html", {"analysis": analysis})
