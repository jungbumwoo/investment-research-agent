# 프로젝트 구조

투자 리서치 서비스의 목표 디렉토리 구조입니다.

```text
investment-research/
├── app/
│   ├── main.py
│   ├── config.py
│   │
│   ├── api/
│   │   ├── market.py
│   │   ├── stocks.py
│   │   ├── analyses.py
│   │   └── watchlist.py
│   │
│   ├── domain/
│   │   ├── market.py
│   │   ├── stock.py
│   │   ├── financial.py
│   │   └── analysis.py
│   │
│   ├── workflows/
│   │   ├── market_workflow.py
│   │   ├── stock_workflow.py
│   │   └── evaluation_workflow.py
│   │
│   ├── analysts/
│   │   ├── sector.py
│   │   ├── screener.py
│   │   ├── macro.py
│   │   ├── sentiment.py
│   │   ├── company.py
│   │   ├── financial.py
│   │   ├── earnings_call.py
│   │   └── technical.py
│   │
│   ├── quantitative/
│   │   ├── indicators.py
│   │   ├── stock_scoring.py
│   │   └── financial_metrics.py
│   │
│   ├── providers/
│   │   ├── market_data.py
│   │   ├── financial_data.py
│   │   ├── transcripts.py
│   │   ├── news.py
│   │   └── macro.py
│   │
│   ├── repositories/
│   ├── web/             # 분석 결과 HTML: routes, filters, templates, static
│   ├── prompts/
│   ├── jobs/
│   ├── llm/
│   └── core/
│
├── docs/
│   ├── api.md
│   └── architecture.md
├── ml/                  # Phase 4
├── tests/
├── evaluations/
├── migrations/
├── docker-compose.yml
└── pyproject.toml
```

구현할 엔드포인트 목록은 [API 명세](api.md)에서 확인할 수 있습니다.
