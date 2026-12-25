---
id: DEC-0003
title: 작업 선점 결과를 AnalysisDetail로 통일한다
date: 2026-12-25
impact: significant
problem_raised_by: human
decided_by: human
decision_kind: override
follows_llm_recommendation: no
status: confirmed
supersedes: []
superseded_by: []
related: [DEC-0001, DEC-0002, app/domain/analysis.py, app/repositories/analysis.py]
---

# DEC-0003 · 작업 선점 결과를 AnalysisDetail로 통일한다

## Problem
사용자가 선점 시각 측정을 실행기로 옮긴 뒤 별도 선점 모델의 필요성을 재검토했다.

## Options considered
| # | 선택지 | 제안자 | 장점 | 비용 |
|---|---|---|---|---|
| 1 | ClaimedAnalysis | llm | 실행기 전용 필드를 분리한다 | 생성 시각 한 필드만을 위한 하위 타입이 남는다 |
| 2 | 분석 정보와 생성 시각 튜플 | llm | 기존 상세 모델을 유지한다 | 호출자가 두 값을 분리해야 한다 |
| 3 | AnalysisDetail 하나 | human | 조회와 선점에 같은 타입을 사용한다 | 모델 생성 시 생성 시각이 필수다 |

## LLM recommendation
기존 상세 모델을 유지하기 위해 튜플을 권했다.

## Decision
사용자가 선점 성공 시 `AnalysisDetail`만 반환하도록 지정했다. 선점 실패 시에는 기존대로 `None`을 반환한다.

## Rationale
별도 이유는 제시하지 않았다.

## Impact
- **Level:** significant
- **Why this level:** 저장소와 실행기, 워크플로가 공유하는 모델의 계약이 바뀐다.
- **Affected:** `AnalysisDetail`, `ResearchRepository.claim()`, 워크플로 테스트
- **Tradeoffs and follow-ups:** 내부 생성 시각이 조회 응답에 노출되는지 테스트한다.

## Status history
- 2026-12-25 · confirmed · 사용자가 단일 반환 모델을 지정했다.
