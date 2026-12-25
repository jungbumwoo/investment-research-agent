import json
import os

from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_openai import ChatOpenAI


def market_model(node: str, source_id: str, summary: str):
    provider = os.getenv("LLM_PROVIDER", "fixed")
    if provider == "openai":
        return ChatOpenAI(
            model=os.getenv("LLM_MODEL", "gpt-4.1-mini"),
            max_retries=0,
            timeout=60,
        ).bind(response_format={"type": "json_object"})
    if provider != "fixed":
        raise ValueError("Unsupported LLM_PROVIDER")
    response = json.dumps({"summary": summary, "source_id": source_id}, ensure_ascii=False)
    return FakeListChatModel(name=node, responses=[response])
