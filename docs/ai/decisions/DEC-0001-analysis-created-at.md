---
id: DEC-0001
title: 분석 생성 시각은 DB가 필수 값으로 기록한다
date: 2026-12-25
impact: significant
problem_raised_by: human
decided_by: human
decision_kind: instruction
follows_llm_recommendation: yes
status: confirmed
supersedes: []
superseded_by: []
related: [analyses.created_at, app/repositories/analysis.py, app/jobs/executor.py]
---

# DEC-0001 · 분석 생성 시각은 DB가 필수 값으로 기록한다

## Problem
사용자가 작업 생성부터 실행기가 작업을 확보할 때까지의 대기 시간 측정을 요청했다.

## Options considered
| # | 선택지 | 제안자 | 장점 | 비용 |
|---|---|---|---|---|
| 1 | 프로세스 타이머를 실행기에 전달 | llm | 스키마 변경이 작다 | 프로세스에 종속되고 호출 인자가 늘어난다 |
| 2 | 생성 시각을 DB에 저장하고 기존 행의 NULL 허용 | llm | 과거 생성 시각이 누락된 행도 처리한다 | 대기 시간 누락 처리가 필요하다 |
| 3 | DB에서 생성 시각을 자동으로 채우고 NOT NULL 적용 | human | 모든 작업의 대기 시간을 계산할 수 있다 | 기존 작업이 없다는 전제가 필요하다 |

## LLM recommendation
워커가 분리돼도 생성 시각을 조회할 수 있도록 DB에 저장하는 방식을 권했다.

## Decision
사용자가 기존 작업이 없다고 가정하고 `created_at`을 `NOT NULL`로 선언해 DB가 값을 생성하도록 지시했다.

## Rationale
사용자가 기존 작업이 없는 환경을 전제로 지정했다. 그 밖의 이유는 제시하지 않았다.

## Impact
- **Level:** significant
- **Why this level:** 마이그레이션, 저장소, 실행기가 함께 사용하는 시간 기준을 결정한다.
- **Affected:** `analyses.created_at`, `ResearchRepository.claim()`, `SampleExecutor.submit()`
- **Tradeoffs and follow-ups:** 과거 작업이 있는 환경에서는 실제 생성 시각을 복원할 방법을 먼저 정해야 한다.

## Status history
- 2026-12-25 · confirmed · 사용자가 DB 기본값 및 NOT NULL을 지정했다.
