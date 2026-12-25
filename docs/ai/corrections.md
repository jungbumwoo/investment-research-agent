# 구현 피드백

## 2026-12-25 · 작업 선점 반환 타입

- 대상은 `app/repositories/analysis.py`와 `app/domain/analysis.py`다.
- 선점 시각을 실행기로 옮긴 후에도 전용 모델을 유지했고, 이를 제거하는 방안으로 튜플 반환을 제안했다.
- 사용자는 [DEC-0003](decisions/DEC-0003-analysis-detail-claim.md)에서 `AnalysisDetail` 하나로 통일하도록 지정했다.
- 재발 방지 규칙은 전용 필드가 줄어든 시점에 기존 모델로 호출부와 외부 응답 계약을 동시에 충족할 수 있는지 먼저 확인하는 것이다.
- 상태는 `confirmed`다.
