from copy import deepcopy
from datetime import date
from uuid import uuid4

import pytest

from app.main import app
from app.repositories.analysis import AnalysisRow
from app.web.filters import linkify

pytestmark = pytest.mark.usefixtures("market_http")


def submit(client, path="market", market="US"):
    response = client.post(f"/v1/analyses/{path}", json={"market": market, "as_of": "2025-01-03"})
    return response.json()["id"]


def edit_row(analysis_id, change):
    with app.state.repository.sessions.begin() as session:
        change(session.get(AnalysisRow, analysis_id))


@pytest.mark.parametrize(("market", "symbol"), [("US", "QQQ"), ("KR", "^KQ11")])
def test_market_page(client, market, symbol):
    """시장 보고서를 HTML로 보여주고 근거 ID를 출처 항목에 연결하며 JSON 응답은 유지한다."""
    # Given
    analysis_id = submit(client, market=market)
    before = client.get(f"/v1/analyses/{analysis_id}").json()

    # When
    response = client.get(f"/analyses/{analysis_id}")

    # Then
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    page = response.text
    assert symbol in page
    assert [page.index(f'id="hypothesis-{key}"') for key in ("sector", "macro", "sentiment")] == sorted(
        page.index(f'id="hypothesis-{key}"') for key in ("sector", "macro", "sentiment")
    )
    assert page.index("S&amp;P 500" if market == "US" else ">KOSPI") < page.index(
        "Invesco QQQ" if market == "US" else ">KOSDAQ"
    )
    assert "종합" in page and "유보" in page and "검색 기록" in page
    uid = before["result"]["hypotheses"]["sector"]["evidence"][0]
    assert f'href="#source-{uid}"' in page
    assert f'id="source-{uid}"' in page
    assert 'http-equiv="refresh"' not in page
    assert client.get(f"/v1/analyses/{analysis_id}").json() == before
    assert client.get("/static/report.css").status_code == 200


def test_stock_page(client):
    """종목 보고서는 요약을 보여준다."""
    analysis_id = submit(client, "stocks/005930", "KR")

    page = client.get(f"/analyses/{analysis_id}").text

    assert "005930" in page
    assert "12M 전" in page and "101.00" in page


@pytest.mark.parametrize(("status", "error", "expected", "refresh"), [
    ("queued", None, "진행 중", True),
    ("running", None, "진행 중", True),
    ("failed", "price_data_failed", "price_data_failed", False),
])
def test_unfinished_pages(client, status, error, expected, refresh):
    """결과가 없는 상태는 안내하며, 진행 중일 때만 자동으로 새로고침한다."""
    analysis_id = str(app.state.repository.create("market", "US", None, date(2025, 1, 3)))
    edit_row(analysis_id, lambda row: (setattr(row, "status", status), setattr(row, "error", error)))

    response = client.get(f"/analyses/{analysis_id}")

    assert response.status_code == 200
    assert expected in response.text
    assert ('http-equiv="refresh"' in response.text) is refresh


@pytest.mark.parametrize("analysis_id", [str(uuid4()), "not-a-uuid"])
def test_missing_analysis(client, analysis_id):
    """없는 ID는 HTML 404를 반환한다."""
    response = client.get(f"/analyses/{analysis_id}")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("text/html")


def test_untrusted_and_irregular_values(client):
    """스크립트는 이스케이프하고 null·빈 목록·모르는 facts·과거 필드도 렌더링한다."""
    # Given
    analysis_id = submit(client)

    def change(row):
        result = deepcopy(row.result)
        attack = '<script>alert(1)</script> [누르기](javascript:alert(1))'
        result["summary"] = attack
        result["findings"]["rankings"] = [{"sector": "XLK", "rank": 1}]
        result["findings"]["inputs"]["prices"] = []
        result["counterarguments"] = []
        action = result["benchmarks"]["QQQ"]["price_action"]
        action.update(pattern=None, turning_at=None, segments=[], missing_reason="incomplete_session")
        source = next(iter(result["sources"].values()))
        source["key"] = "javascript:alert(2)"
        source["facts"] = {"new_field": {"a": None}, "url": "javascript:alert(3)", "summary": attack}
        row.result = result

    edit_row(analysis_id, change)

    # When
    response = client.get(f"/analyses/{analysis_id}")

    # Then
    assert response.status_code == 200
    page = response.text
    assert "<script>" not in page
    assert "&lt;script&gt;" in page
    assert 'href="javascript:' not in page
    assert "incomplete_session" in page
    assert "new_field" in page
    assert "없음" in page


def test_linkify():
    """출처에 있는 ID와 http 마크다운 링크만 연결한다."""
    known, unknown = "a" * 20, "b" * 20

    html = str(linkify(f"({known}, {unknown}) [위키](https://x.org/a_(b)?q=1&r=\"2)", {known: {}}))

    assert f'<a class="ref" href="#source-{known}">{known}</a>' in html
    assert f"#source-{unknown}" not in html and unknown in html
    assert '<a href="https://x.org/a_(b)?q=1&amp;r=&#34;2" rel="noreferrer">위키</a>' in html


def test_report_in_old_format(client):
    """현재 형식으로 읽을 수 없는 과거 보고서는 없는 분석과 구분해 안내한다."""
    analysis_id = submit(client)
    edit_row(analysis_id, lambda row: setattr(
        row, "result", {key: value for key, value in row.result.items() if key != "benchmarks"}
    ))

    response = client.get(f"/analyses/{analysis_id}")

    assert response.status_code == 422
    assert "현재 형식과 다릅니다" in response.text
