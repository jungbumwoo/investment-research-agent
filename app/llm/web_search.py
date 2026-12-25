"""공급자가 실행한 웹 검색과 모델이 선택한 인용을 URL로 대조한다."""

import json
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from app.domain.research import ResearchAnswer, WebResult
from app.providers.market_data import Evidence, MarketError
from app.providers.publication import publication_time


def openai_output(body):
    calls = []
    text = ""
    citations = []
    for item in body["output"]:
        if item["type"] == "web_search_call":
            action = item.get("action") or {}
            queries = action.get("queries") or []
            if not queries and action.get("query"):
                queries = [action["query"]]
            results = list(action.get("sources") or [])
            if action.get("url"):
                results.append(action)
            error = None if item.get("status") == "completed" else item.get("status", "failed")
            calls.append((item["id"], action.get("type", "search"), queries, results, error))
        elif item["type"] == "message":
            for part in item["content"]:
                if part["type"] == "output_text":
                    text = part["text"]
                    citations.extend(a for a in part.get("annotations", []) if a["type"] == "url_citation")
    # 인라인 인용만 있고 검색별 URL 목록이 없을 때도 검색어와의 연결을 추측하지 않는다.
    if citations and calls:
        titles = {entry["url"]: entry.get("title") for entry in citations}
        known = set()
        for _, _, _, entries, _ in calls:
            for entry in entries:
                url = entry.get("url")
                if url in titles and not entry.get("title"):
                    entry["title"] = titles[url]
                known.add(url)
        missing = [entry for entry in citations if entry["url"] not in known]
        if missing:
            calls.append((None, "citation", [], missing, None))
    return calls, text


def anthropic_output(body):
    queries = {}
    calls = []
    text = ""
    for part in body["content"]:
        if part["type"] == "server_tool_use" and part["name"] == "web_search":
            queries[part["id"]] = part["input"].get("query")
        elif part["type"] == "web_search_tool_result":
            uid = part["tool_use_id"]
            query = queries.pop(uid, None)
            results = part["content"]
            # 검색 전의 설명은 버리고 마지막 검색 뒤의 답변만 모은다.
            text = ""
            if isinstance(results, list):
                calls.append((uid, "search", [query] if query else [], results, None))
            else:
                calls.append((uid, "search", [query] if query else [], [], results["error_code"]))
        elif part["type"] == "text":
            # 인용이 붙은 답변은 여러 텍스트 블록으로 나뉘어 온다.
            text += part["text"]
    for uid, query in queries.items():
        calls.append((uid, "search", [query] if query else [], [], "missing_result"))
    return calls, text


def parse_answer(text):
    # Claude는 도구 실행 전후의 설명과 최종 JSON을 별도 텍스트 블록에 담을 수 있다.
    text = text.strip().removesuffix("```").strip()
    if "```json" in text:
        text = text.rsplit("```json", 1)[1].strip()
    elif not text.startswith("{") and "\n{" in text:
        text = text[text.index("\n{"):].strip()
    return ResearchAnswer.model_validate_json(text)


def resolve(body, book: Evidence, cutoff: datetime, requested_at: datetime, data):
    """웹 자료는 도구 응답에 존재하고 시점이 검증된 경우에만 분석 근거 ID를 부여한다."""
    claude = book.analyst == "counter"
    provider = "Anthropic" if claude else "OpenAI"
    calls, text = anthropic_output(body) if claude else openai_output(body)
    answer = parse_answer(text)
    start = cutoff - timedelta(days=90)
    if not calls:
        record = book.search(provider + " web_search", None, start, cutoff)
        record.purpose = answer.purpose
        record.queried_at = requested_at
        record.error = "search_not_executed"
    results = {}
    for uid, action, queries, entries, error in calls:
        record = book.search(provider + " web_search", queries[0] if len(queries) == 1 else None, start, cutoff)
        record.queries = queries
        record.purpose = answer.purpose
        record.action = action
        record.tool_id = uid
        record.queried_at = requested_at
        record.error = error or (None if entries else "no_results_returned")
        for entry in entries:
            url = entry.get("url")
            if not url or not url.startswith(("https://", "http://")):
                continue
            result = WebResult(url=url, title=entry.get("title"), excluded=error or "not_cited")
            record.results.append(result)
            if not error:
                results.setdefault(url, []).append((record, result))

    links = {}
    cited = {citation.url: citation.summary for citation in answer.citations}
    for url, summary in cited.items():
        if url not in results:
            raise MarketError(f"{book.analyst}_invalid_source")
        published, reason = publication_time(url, cutoff)
        if published is None and not reason:
            reason = "publication_time_unknown"
        if published and published < start:
            reason = "outside_window"
        if published and published > cutoff:
            reason = "after_close"
        for record, result in results[url]:
            result.published_at = published
            result.excluded = reason
            if reason:
                continue
            result.summary = summary
            uid = book.add(record, url, published, {
                "url": url, "title": result.title, "summary": summary,
                "time_basis": "original_publication",
            }, published=published, publisher=urlsplit(url).hostname)
            result.source_id = uid
            links[url] = uid

    analysis = answer.analysis
    claims = analysis["arguments"] if claude else [analysis]
    for claim in claims:
        ids = []
        excluded = False
        for key in claim["evidence"]:
            if key in links:
                ids.append(links[key])
            elif key in cited:
                excluded = True
            elif key.startswith(("https://", "http://")):
                raise MarketError(f"{book.analyst}_invalid_source")
            else:
                ids.append(key)
        if excluded:
            # 한 응답 안에서 유효 근거와 결측을 구분할 수 없는 주장을 후속 모델에 전달하지 않는다.
            reason = "웹 근거의 마감 전 공개 여부 또는 분석 기간을 확인할 수 없어 판단을 유보합니다."
            if claude:
                claim.update(evidence=[], alternative="근거 부족", impact="판단 유보", opinion=reason)
            else:
                symbols = tuple(symbol + "/1d/" for symbol in data["benchmarks"])
                daily = [uid for uid, source in data["sources"].items() if source["key"].startswith(symbols)]
                claim.update(segment="daily", evidence=daily, observation="가격 자료만 확인 가능",
                             summary="근거 부족", limitation=reason)
        else:
            claim["evidence"] = list(dict.fromkeys(ids))
    return json.dumps(analysis, ensure_ascii=False)
