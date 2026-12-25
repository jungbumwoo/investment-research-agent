---
id: DEC-0002
title: 서비스 검증은 웹 화면이 JSON 응답을 반영하는지 확인한다
date: 2026-12-25
impact: local
problem_raised_by: human
decided_by: human
decision_kind: instruction
follows_llm_recommendation: none
status: confirmed
supersedes: []
superseded_by: []
related: [docs/ai/verify-service.md, app/web/routes.py, app/web/templates, "GET /analyses/{id}"]
---

# DEC-0002 · 서비스 검증은 웹 화면이 JSON 응답을 반영하는지 확인한다

## Problem
분석 결과 웹 페이지 `GET /analyses/{id}`가 추가됐지만 [서비스 검증 절차](../verify-service.md)는 JSON API만 확인했다. 사용자가 새 API도 검증 대상에 넣도록 요청했다.

## Options considered
| # | 선택지 | 제안자 | 장점 | 비용 |
|---|---|---|---|---|
| 1 | 검증 절차에 웹 페이지의 JSON 반영 확인을 추가 | human | JSON과 화면의 불일치를 검증에서 발견한다 | 보고서 필드를 바꾸면 검증 항목도 함께 확인해야 한다 |

다른 선택지는 논의하지 않았다.

## LLM recommendation
사전에 권한 방식은 없었다.

## Decision
서비스 검증에서 새 웹 페이지 API를 확인하고, JSON 응답이 웹 화면에 반영되는지 검증한다.

## Rationale
사용자가 별도의 이유를 제시하지 않았다.

## Impact
- **Level:** local
- **Why this level:** 서비스 검증 문서의 확인 항목을 정하며 제품 코드와 API 계약은 바꾸지 않는다.
- **Affected:** `docs/ai/verify-service.md`
- **Tradeoffs and follow-ups:** 글자 포함 여부를 비교하는 스크립트와 브라우저 확인 항목은 이 지시를 구현하며 LLM이 정한 방식이다. 값의 위치와 숫자 표시 형식은 스크립트로 확인하지 않는다.

## Status history
- 2026-12-25 · confirmed · 사용자가 검증 항목 추가를 지시하고 기록안 저장을 승인했다.
