from datetime import date

from pydantic import ValidationError

from app.domain.analysis import Market
from app.domain.market import Commentary
from app.llm.market import market_model
from app.prompts.market import MARKET_PROMPT


TASKS = {
    "sector": "수익률과 순위를 보고 선두 섹터의 흐름을 설명한다.",
    "macro": "거시지표의 방향과 시장에 미칠 영향을 설명한다.",
    "sentiment": "뉴스에 드러난 투자 심리를 설명한다.",
}


class AnalystError(Exception):
    pass


def interpret(
    node: str, market: Market, day: date, source_id: str, data: str, fixed_summary: str
) -> Commentary:
    try:
        chain = MARKET_PROMPT | market_model(node, source_id, fixed_summary)
        message = chain.invoke({
            "market": market, "day": day, "source_id": source_id,
            "task": TASKS[node], "data": data,
        })
    except Exception:
        # 공급자 오류 메시지에는 인증 정보나 요청 내용이 포함될 수 있다.
        raise AnalystError(f"{node}_model_failed") from None
    try:
        result = Commentary.model_validate_json(message.content)
    except (ValidationError, TypeError) as exc:
        raise AnalystError(f"{node}_invalid_response") from exc
    if result.source_id != source_id:
        raise AnalystError(f"{node}_invalid_source")
    return result
