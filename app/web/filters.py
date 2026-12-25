"""템플릿의 표시 형식. LLM과 웹에서 온 문자열은 이스케이프한 뒤에만 HTML로 만든다."""

import json
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from markupsafe import Markup

EMPTY = "없음"
STATUS_LABELS = {"queued": "대기", "running": "실행 중", "succeeded": "완료", "failed": "실패"}
FACT_LABELS = {
    "open": "시가", "high": "고가", "low": "저가", "close": "종가", "previous": "전일 종가",
    "opened": "장 시작", "closed": "장 마감", "symbol": "심볼", "sector": "섹터", "etf": "ETF",
    "close_5d_ago": "5거래일 전 종가", "close_20d_ago": "20거래일 전 종가",
    "return_pct": "수익률(%)", "return_5d_pct": "5일 수익률(%)", "return_20d_pct": "20일 수익률(%)",
    "daily_return_pct": "당일 수익률(%)", "relative_pp": "상대수익률(%p)",
    "relative_daily_pp": "당일 상대수익률(%p)", "segment": "구간", "start": "시작",
    "title": "제목", "summary": "요약", "url": "원문", "from": "시작", "first": "시작값", "last": "마지막값",
    "benchmark": "벤치마크", "proxy_etf": "대용 ETF", "method": "산출 방법", "currency": "통화",
    "estimated_value": "추정 거래대금", "comparable_days": "비교 거래일 수",
    "vs_prior_pct": "전일 대비(%)", "returns_pct": "기간 수익률(%)", "momentum_all_positive": "3M~12M 모두 양수", "basis": "산출 기준", "date": "거래일",
    "asset": "자산", "role": "구분", "change_bp": "변화(bp)", "change_pct": "변화율(%)", "vs_20d_pct": "20일 평균 대비(%)",
}
# 마크다운 링크(URL 안의 괄호 한 겹 허용) 또는 20자리 근거 ID
TOKEN = re.compile(
    r"\[(?P<label>[^\]\n]*)\]\((?P<url>https?://(?:[^\s()]|\([^\s()]*\))+)\)"
    r"|(?<![0-9a-zA-Z])(?P<source>[0-9a-f]{20})(?![0-9a-zA-Z])"
)


def localtime(value, zone: str) -> str:
    if value is None:
        return EMPTY
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            return value
    if not isinstance(value, datetime):
        return str(value)
    if value.tzinfo is None:
        return value.strftime("%Y-%m-%d %H:%M")
    return value.astimezone(ZoneInfo(zone)).strftime("%Y-%m-%d %H:%M")


def pct(value, unit: str = "%") -> str:
    return EMPTY if value is None else f"{value:+.2f}{unit}"


def pp(value) -> str:
    return pct(value, "%p")


def price(value) -> str:
    return EMPTY if value is None else f"{value:,.2f}"


def safe_url(value) -> str | None:
    if isinstance(value, str) and value.lower().startswith(("https://", "http://")):
        return value
    return None


def ordered(mapping: dict, preferred) -> list[tuple]:
    """DB의 JSON 키 순서와 관계없이 정해진 순서로 보여준다. 목록에 없는 키는 뒤에 둔다."""
    keys = [key for key in preferred if key in mapping]
    keys += [key for key in mapping if key not in keys]
    return [(key, mapping[key]) for key in keys]


def linkify(text, sources=None) -> Markup:
    """문장 속 마크다운 링크와 출처에 있는 근거 ID를 링크로 바꾼다."""
    if not text:
        return Markup(EMPTY)
    sources = sources or {}
    parts, end = [], 0
    for match in TOKEN.finditer(text):
        uid = match["source"]
        if uid and uid not in sources:
            continue
        parts.append(Markup.escape(text[end:match.start()]))
        if uid:
            parts.append(Markup('<a class="ref" href="#source-{0}">{0}</a>').format(uid))
        else:
            parts.append(Markup('<a href="{}" rel="noreferrer">{}</a>').format(match["url"], match["label"]))
        end = match.end()
    parts.append(Markup.escape(text[end:]))
    return Markup("").join(parts)


def fact(value) -> str:
    """알 수 없는 구조의 값도 잃지 않고 문자열로 보여준다."""
    if value is None:
        return EMPTY
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)
