# 개발 TODO

## 분석 작업 모니터링

대상은 [SampleExecutor.submit()](../app/jobs/executor.py)과 [분석 저장소](../app/repositories/analysis.py)다.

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
