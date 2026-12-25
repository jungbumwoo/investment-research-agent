import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.llm.web_search import resolve
from app.providers import publication
from app.providers.market_data import Evidence, MarketError

CLOSE = datetime(2025, 1, 3, 21, tzinfo=UTC)
URL = "https://example.org/economy"


def article(monkeypatch, html):
    def connect(host, port, **kwargs):
        assert host == "example.org"
        return [(None, None, None, None, ("93.184.216.34", port))]

    def respond(client, request, **kwargs):
        assert request.url.host == "93.184.216.34"
        assert request.extensions["sni_hostname"] == request.headers["host"] == "example.org"
        return httpx.Response(200, headers={"content-type": "text/html"},
                              stream=httpx.ByteStream(html.encode()))

    monkeypatch.setattr(publication.socket, "getaddrinfo", connect)
    monkeypatch.setattr(httpx.Client, "send", respond)


def search_response(url, query="미국 제조업지표 실제 발표치"):
    answer = dict(purpose="지표 발표와 가격 변곡점 비교", citations=[dict(url=url, summary="고용 지표 발표")],
                  analysis=dict(evidence=[url]))
    return {"output": [
        {"type": "web_search_call", "id": "ws", "status": "completed", "action": {
            "type": "search", "sources": [{"url": URL}], "queries": [query] if query else [],
        }},
        {"type": "message", "content": [{"type": "output_text", "text": json.dumps(answer),
                                        "annotations": [{"type": "url_citation", "url": URL, "title": "고용"}]}]},
    ]}


def test_openai_verified_url(monkeypatch):
    """도구 응답에 등장한 원문이 장중에 공개됐으면 검색 결과와 가설을 같은 ID로 연결한다."""
    # Given
    book = Evidence("macro")
    body = search_response(URL)
    article(monkeypatch, '<meta property="article:published_time" content="2025-01-03T14:00:00-05:00">')

    # When
    answer = json.loads(resolve(body, book, CLOSE, CLOSE, {}))

    # Then
    uid, = answer["evidence"]
    record, = book.searches
    assert record.query == "미국 제조업지표 실제 발표치"
    assert record.found == [uid]
    assert record.results[0].source_id == uid
    assert book.sources[uid].facts["summary"] == "고용 지표 발표"
    assert book.sources[uid].key == URL
    assert book.sources[uid].published_at == CLOSE - timedelta(hours=2)


@pytest.mark.parametrize("html", [
    '<meta property="article:published_time" content="2025-01-03T16:01:00-05:00">',
    '<meta property="article:published_time" content="2025-01-03">',
    '<script type="application/ld+json">{"datePublished":"2025-01-02T12:00:00Z",'
    '"dateModified":"2025-01-03T21:01:00Z"}</script>',
    '<meta property="article:modified_time" content="2025-01-03T12:00:00Z">',
])
def test_no_time_or_after_close(monkeypatch, html):
    """마감 뒤 작성·수정된 글과 시점이 불분명한 기사는 조회 기록에만 남기고 가격 근거로 유보한다."""
    # Given
    article(monkeypatch, html)
    body = search_response(URL, query=None)
    book = Evidence("macro")
    data = {"benchmarks": {"QQQ": {}}, "sources": {"price": {"key": "QQQ/1d/2025-01-03"}}}

    # When
    answer = json.loads(resolve(body, book, CLOSE, CLOSE, data))

    # Then
    record, = book.searches
    assert record.query is None
    assert record.purpose
    assert record.results[0].excluded
    assert record.results[0].url == URL
    assert not record.found and not book.sources
    assert answer["evidence"] == ["price"]
    assert answer["summary"] == "근거 부족"


def test_fabricated_citation(monkeypatch):
    """도구 결과에 없는 URL을 모델이 생성하면 원문 조회 전에 거부한다."""
    # Given
    body = search_response("https://example.org/invented")
    monkeypatch.setattr(publication.socket, "getaddrinfo", lambda *a, **kw: pytest.fail("unexpected DNS"))

    # When
    with pytest.raises(MarketError) as exc:
        resolve(body, Evidence("sector"), CLOSE, CLOSE, {})

    # Then
    assert str(exc.value) == "sector_invalid_source"


def test_anthropic_rebuttal(monkeypatch):
    """Claude의 검색 키로 도구 결과와 검색어를 짝짓고 반론의 근거를 ID로 바꾼다."""
    # Given
    article(monkeypatch, '<script type="application/ld+json">{"datePublished":"2025-01-03T10:00:00Z"}</script>')
    book = Evidence("counter")
    answer = dict(purpose="예상치와 상반된 자료", citations=[dict(url=URL, summary="가격 하락 선행")],
                  analysis={"arguments": [{"target": "macro", "evidence": [URL]}]})
    body = {"content": [
        {"type": "server_tool_use", "name": "web_search", "id": "srv",
         "input": {"query": "고용 발표 전 선물 추세"}},
        {"type": "web_search_tool_result", "tool_use_id": "srv",
         "content": [{"url": URL, "title": "고용", "page_age": "2026-01-01"}]},
        {"type": "text", "text": json.dumps(answer)},
    ]}

    # When
    output = json.loads(resolve(body, book, CLOSE, CLOSE, {}))

    # Then
    record, = book.searches
    assert record.tool_id == "srv"
    assert record.query == "고용 발표 전 선물 추세"
    assert record.found == output["arguments"][0]["evidence"]
    assert book.sources[record.found[0]].facts["title"] == "고용"


def test_anthropic_split_answer():
    """인용 때문에 나뉜 답변 블록은 이어 붙이고 검색 전 설명은 제외한다."""
    # Given
    answer = json.dumps(dict(purpose="가설 재검토", citations=[], analysis={"arguments": []}))
    response = {"content": [
        {"type": "text", "text": "검색하겠습니다."},
        {"type": "server_tool_use", "name": "web_search", "id": "call", "input": {"query": "수치"}},
        {"type": "web_search_tool_result", "tool_use_id": "call", "content": []},
        {"type": "text", "text": answer[:20]},
        {"type": "text", "text": answer[20:]},
    ]}

    # When
    output = json.loads(resolve(response, Evidence("counter"), CLOSE, CLOSE, {}))

    # Then
    assert output == {"arguments": []}


def test_private_result_rejected(monkeypatch):
    """공개 URL의 DNS가 내부 주소로 해석되면 HTTP 연결을 차단한다."""
    # Given
    monkeypatch.setattr(publication.socket, "getaddrinfo", lambda *a, **kw: [
        (None, None, None, None, ("127.0.0.1", 443)),
    ])
    monkeypatch.setattr(httpx.Client, "send", lambda *a, **kw: pytest.fail("unexpected request"))

    # When
    published, error = publication.publication_time(URL, CLOSE)

    # Then
    assert published is None
    assert error == "non_public_address"


def test_hidden_queries_keep_search_purpose(monkeypatch):
    """검색어와 검색별 URL이 생략되면 검색 목적과 인라인 인용을 별개로 보관한다."""
    # Given
    article(monkeypatch, '<meta property="article:published_time" content="2025-01-03T14:00:00Z">')
    body = search_response(URL, query=None)
    body["output"][0]["action"].pop("sources")
    book = Evidence("sector")

    # When
    output = json.loads(resolve(body, book, CLOSE, CLOSE, {}))

    # Then
    search, citation = book.searches
    assert not search.queries
    assert search.query is None
    assert search.purpose
    assert not search.found
    assert citation.action == "citation"
    assert citation.tool_id is None
    assert citation.found == output["evidence"]


def test_anthropic_search_error():
    """반론 모델의 검색 도구가 실패하면 공급자 오류 코드와 검색어를 남긴다."""
    # Given
    book = Evidence("counter")
    answer = dict(purpose="가설 재검토", citations=[], analysis={"arguments": []})
    response = {"content": [
        {"type": "server_tool_use", "name": "web_search", "id": "call",
         "input": {"query": "공개 당시 수치"}},
        {"type": "web_search_tool_result", "tool_use_id": "call",
         "content": {"type": "web_search_tool_result_error", "error_code": "max_uses_exceeded"}},
        {"type": "text", "text": json.dumps(answer)},
    ]}

    # When
    resolve(response, book, CLOSE, CLOSE, {})

    # Then
    record, = book.searches
    assert record.query == "공개 당시 수치"
    assert record.error == "max_uses_exceeded"
    assert record.found == []
    assert not book.sources
