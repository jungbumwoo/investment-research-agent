import os
from time import monotonic, sleep

import httpx
import pytest


@pytest.mark.skipif(not os.getenv("TEST_API_URL") or os.getenv("RUN_LIVE_MARKET") != "1", reason="TEST_API_URL and RUN_LIVE_MARKET=1 required")
@pytest.mark.parametrize("market", ["US", "KR"])
def test_market_snapshot_over_http(market):
    """외부 데이터와 실모델을 사용하는 API로 분석을 제출하면 최신 보고서와 섹터 순위가 같은 분석을 가리킨다."""
    # Given
    params = {"market": market}
    with httpx.Client(base_url=os.environ["TEST_API_URL"]) as client:
        # When
        submission = client.post("/v1/analyses/market", json=params)
        analysis_id = submission.json()["id"]
        deadline = monotonic() + 900
        while True:
            detail = client.get(f"/v1/analyses/{analysis_id}").json()
            if detail["status"] in ("succeeded", "failed") or monotonic() >= deadline:
                break
            sleep(1)
        report = client.get("/v1/market/latest", params=params)
        rankings = client.get("/v1/sectors/rankings", params=params)

    # Then
    assert submission.status_code == 202
    assert detail["status"] == "succeeded", detail["error"]
    assert report.status_code == rankings.status_code == 200
    assert report.json() == detail
    assert rankings.json()["analysis_id"] == analysis_id
    assert rankings.json()["as_of"] == detail["as_of"]
    assert rankings.json()["rankings"] == detail["result"]["findings"]["rankings"]
