---
name: write-pytest-tests
description: 이 프로젝트의 Python pytest 테스트를 새로 작성하거나 수정할 때 사용한다. 각 테스트에 한국어 설명 docstring을 추가하고 Given–When–Then 순서로 작성한다.
---

# pytest 테스트 작성

새로 작성하거나 수정하는 각 테스트 함수에 다음 규칙을 적용한다.

- 함수 본문의 첫 문장에 한국어 docstring을 작성한다. 어떤 조건에서 어떤 동작을 하면 어떤 결과를 기대하는지 구체적으로 설명한다. 매개변수화한 테스트는 모든 사례에 공통인 동작을 설명한다.
- 빈 줄로 세 단계를 구분하고 각 단계의 시작에 `# Given`, `# When`, `# Then` 주석을 순서대로 작성한다.
  - **Given** — 입력값과 사전 상태를 준비한다. fixture가 준비를 모두 담당하면 주석에 해당 전제 조건을 적는다.
  - **When** — 검증할 동작을 실행하고 결과를 변수에 담는다.
  - **Then** — 반환값, 상태 변화, 오류 코드 등 관찰 가능한 결과를 검증한다.
- 독립적인 시나리오는 별도 테스트로 나누거나 `pytest.mark.parametrize`로 묶는다. 기존 테스트를 정리할 때는 원래 검증하던 조건을 모두 유지한다.

## API 테스트 예시

단위 테스트는 `tests/units/`, 통합 테스트는 `tests/integration/`에 작성하고 공통 fixture는 `tests/conftest.py`에 둔다.
아래는 `tests/integration/test_analysis_api.py`에서 공통 `client` fixture를 활용한 예시다.

```python
def test_symbol_must_match_market(client):
    """한국 종목 005930을 미국 시장으로 분석 요청하면 API가 422를 반환한다."""
    # Given
    symbol = "005930"
    body = {"market": "US"}

    # When
    response = client.post(f"/v1/analyses/stocks/{symbol}", json=body)

    # Then
    assert response.status_code == 422
```

작성 후 해당 테스트를 `python -m pytest`로 실행하고, 각 테스트의 docstring과 검증 내용이 일치하는지 확인한다.
