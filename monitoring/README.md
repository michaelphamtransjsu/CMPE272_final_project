# Monitoring and alerts · Person 2

## Objective

Determine the current state of each test run and generate actionable failure and stall alerts. Own the event handler, periodic stale-run check, threshold configuration, and stored run and alert records.

## Input

Place an accepted event from Person 1 in `input/accepted_event.json`. For independent development, use this example with a controllable clock.

```json
{
  "event_id": "EVT-002",
  "run_id": "RUN-1042",
  "unit_id": "CT-007",
  "environment": "lab-a",
  "reported_at": "2026-11-28T18:02:00Z",
  "reported_status": "running",
  "step": "memory_check",
  "progress_pct": 40,
  "error_code": null,
  "received_at": "2026-11-28T18:02:03Z"
}
```

## Output and handoff

Write expected records to `output/current_run.json` and `output/alert.json`. Person 3 reads the corresponding database records for the run list and alerts API. Here is a proposed demo case with a ten-minute timeout and two consecutive stale checks at 18:13 and 18:14 UTC.

```json
{
  "run_id": "RUN-1042",
  "unit_id": "CT-007",
  "state": "stalled",
  "step": "memory_check",
  "last_reported_at": "2026-11-28T18:02:00Z",
  "last_received_at": "2026-11-28T18:02:03Z",
  "last_event_id": "EVT-002"
}
```
```json
{
  "alert_id": "ALT-001",
  "run_id": "RUN-1042",
  "reason": "missing_update",
  "opened_at": "2026-11-28T18:14:00Z",
  "resolved_at": null
}
```

## Build and verify independently

1. Process events by run ID. Use station report time to order updates and a deterministic tie-breaker for equal times. Keep late events in history without rolling back the current state or resetting its freshness clock.
2. For a newly reported failure, set the state to `failed` and open one failure alert for the incident. Preserve the station error code in the event history.
3. Periodically check running tests using the receipt time of the latest applicable update. Make the timeout and check count configurable. Emit one stall alert when the threshold is met, and reuse that alert on subsequent checks. Exclude completed runs.
4. Feed the example event, advance the clock, and verify the two records above. Send a newer running update and verify that the state returns to `running` and the same alert gains a resolution time. Replay both events and confirm the number of alerts stays unchanged.
