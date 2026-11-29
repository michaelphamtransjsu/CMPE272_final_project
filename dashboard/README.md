# Dashboard and end-to-end demo · Person 4

## Objective

Build the React dashboard an engineer uses to find a troubled run, inspect the last station update, and understand its alert. Own the frontend build, dashboard tests, and final walkthrough.

## Input

Use `input/` for mock JSON responses matching [Person 3's API](../api/README.md). Begin with this response from `GET /runs`. Configure the API base URL so the same screens can later read the deployed service.

```json
{
  "runs": [
    {
      "run_id": "RUN-1042",
      "unit_id": "CT-007",
      "state": "stalled",
      "step": "memory_check",
      "last_reported_at": "2026-11-28T18:02:00Z",
      "last_received_at": "2026-11-28T18:02:03Z",
      "last_event_id": "EVT-002"
    }
  ]
}
```

## Output and handoff

Deliver a dashboard with a current-run list, run timeline, alerts, and analytics. Keep expected demo results and screenshots in `output/`. Give the team a repeatable walkthrough with the upload, expected screen change, and evidence for each scenario.

## Build and verify independently

1. Show queued, running, passed, failed, and stalled states. Fetch `/runs` on load and refresh it periodically. Display the last successful refresh and surface API errors so users can recognize old data.
2. On run selection, request `/runs/{run_id}/history`. Show timestamps, step, progress, and any reported error code. Use `/alerts` to explain why a run was flagged and whether the alert has resolved.
3. Display the four values from `/metrics`. Render a null rate or duration as unavailable. Verify empty lists, a selected run with a failure, and a temporarily unreachable API using mocks.
4. Switch to the integrated API and coordinate the following demo checks with the component owners.

| Input or action | Expected visible result |
|---|---|
| Upload queued, running, then passed events for one run | One row advances through all three states and the timeline retains three updates. |
| Upload a failure for another run | The failed step, error code, and one failure alert are visible. |
| Stop updates for a running test, then resume | The run becomes stalled after the configured checks. A fresh update resolves the alert. |
| Repeat an event, then upload an older distinct event | The duplicate adds no history entry. The older event appears in chronological order without changing current state. |
| Upload malformed JSON | The dashboard retains the last valid state. Person 1 shows the rejection in the ingestion log. |
