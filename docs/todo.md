# 개발 TODO

## 분석 작업 모니터링

대상은 [AnalysisExecutor.submit()](../app/jobs/executor.py)과 [분석 저장소](../app/repositories/analysis.py)다.

- [x] 실행한 분석마다 `analysis_id`, `status`, `queue_lag_ms`, `workflow_duration_ms`를 성공·실패 로그에 기록한다.
- [ ] `queued` 작업 수와 `running` 작업 수를 주기적으로 수집해 작업이 쌓이는지 확인한다.
- [ ] 아직 선점되지 않은 작업 중 가장 오래된 작업의 대기 시간을 DB 현재 UTC 시각과 `MIN(created_at)`의 차이로 측정한다. 대기열이 비어 있으면 0으로 표시한다.
- [ ] 시장·종목 분석별로 대기 시간과 워크플로 실행 시간의 p50, p95, p99를 대시보드에 표시한다.
- [ ] 평상시 작업량과 처리 시간 분포를 기준으로 대기 건수, 최장 대기 시간, 실행 시간의 경고 임계값과 지속 시간을 정한다.

### 로그 확인

```sh
docker compose logs -f api | grep 'queue_lag_ms='
```

- `queue_lag_ms`는 DB가 기록한 생성 시각부터 `claim()` 성공 직후 실행기가 읽은 UTC 시각까지의 밀리초다. DB와 실행기 사이의 시계 차이가 측정값에 반영된다.
- `workflow_duration_ms`는 워크플로 실행에 걸린 밀리초다. 작업 선점과 최종 DB 저장 시간은 제외한다.

완료 로그만으로는 아직 대기 중인 작업을 볼 수 없으므로 대기열 지표는 DB에서 별도로 수집한다.

## 시세 DB 종목 추가

2026-12-25에 [시세 DB](../README.md#시세-db)를 확인했을 때 아래 종목은 `instrument`에 등록돼 있지 않아 Yahoo Finance에서 조회한다. 적재는 시세 DB를 관리하는 `billionaire` 프로젝트에서 한다. 점검 목록의 원본은 [market_data.py](../app/providers/market_data.py)다.

### ETF 일봉

`type`을 `ETF`로 등록하고 `1d` 일봉을 수집하면 이 프로젝트의 코드 수정 없이 DB를 사용한다. 시장 분석은 필요한 21거래일이 모두 있어야 DB를 사용한다.

- [ ] 미국 섹터 ETF를 등록·수집한다: `XLF`, `XLV`, `XLY`, `XLP`, `XLI`, `XLU`, `XLB`, `XLRE`
- [ ] 한국 섹터 ETF를 `KRX`에 6자리 코드로 등록·수집한다: `091160`, `091170`, `091180`, `117680`, `117700`, `117460`
- [ ] 한국 거래대금·심리 ETF를 `KRX`에 6자리 코드로 등록·수집한다: `069500`, `229200`, `132030`
- [ ] 수집기가 한국 ETF 일봉을 가져오는지 확인한다.

### 지수·금리·환율 일봉

`instrument.type`은 `STOCK`, `CRYPTO`, `ETF`만 있으므로 유형과 수집 방식을 먼저 정한다.

- [ ] 지수를 추가한다: `^KS11`, `^KQ11`(`KRX`). DB의 `symbol`은 이 표기를 그대로 사용해야 조회된다.
- [ ] 금리·달러·환율을 추가한다: `^TNX`, `^IRX`, `DX-Y.NYB`, `KRW=X`, `USDJPY=X`. 시장 분석은 이 자료의 전 거래일 일봉을 사용한다.

### 5분봉

- [ ] `SPY`, `QQQ`, `^KS11`, `^KQ11`의 `5m` 봉을 적재한다. 다른 자료는 5분봉을 쓰지 않는다.
- [ ] 이 프로젝트가 5분봉을 DB에서 읽도록 수정한다. 현재는 일봉만 DB에서 읽는다.
