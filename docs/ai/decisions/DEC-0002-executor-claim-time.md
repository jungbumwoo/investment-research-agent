---
id: DEC-0002
title: 실행기가 작업 확보 직후 선점 시각을 읽는다
date: 2026-12-25
impact: significant
problem_raised_by: human
decided_by: human
decision_kind: instruction
follows_llm_recommendation: none
status: confirmed
supersedes: []
superseded_by: []
related: [DEC-0001, app/repositories/analysis.py, app/jobs/executor.py]
---

# DEC-0002 · 실행기가 작업 확보 직후 선점 시각을 읽는다

## Problem
사용자가 대기 시간의 종료 시점을 어느 계층에서 측정할지 지정했다.

## Options considered
| # | 선택지 | 제안자 | 장점 | 비용 |
|---|---|---|---|---|
| 1 | 저장소에서 DB 시각 조회 | llm | 생성과 선점에 같은 시계 사용 | DB별 시각 조회식 필요 |
| 2 | 실행기에서 현재 시각 확인 | human | 작업을 전달받은 시점까지 측정 | DB와 실행기의 시계 차이가 반영됨 |

## LLM recommendation
기존 구현은 DB 시계를 사용했다. 이번 변경은 사용자가 직접 지시했다.

## Decision
사용자가 `claimed_at`을 실행기에서 현재 시각으로 구하도록 지정했다. [DEC-0001](DEC-0001-analysis-created-at.md)의 생성 시각 규칙은 유지한다.

## Rationale
별도 이유는 제시하지 않았다.

## Impact
- **Level:** significant
- **Why this level:** 저장소의 반환값과 실행기의 대기 시간 측정 기준이 함께 바뀐다.
- **Affected:** `ResearchRepository.claim()`, `SampleExecutor.submit()`, `queue_lag_ms`
- **Tradeoffs and follow-ups:** 대기 시간에는 선점 트랜잭션 완료까지의 시간이 포함된다.

## Status history
- 2026-12-25 · confirmed · 사용자가 선점 시각 측정 위치를 지정했다.
