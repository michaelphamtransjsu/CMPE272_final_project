# Backend API and analytics · Person 3

## Objective

Give the dashboard one REST API for current test activity, event history, alerts, and aggregate metrics. Own the API service, deployment configuration for that service, and the shared CI workflow. Each teammate supplies their component's test command.

## Input

Use `input/` for sample event history from Person 1 and current-run and alert records from Person 2. Start with RUN-1042 and the examples in [ingestion](../ingestion/README.md) and [monitoring](../monitoring/README.md). Seed a local store or use an in-memory repository while those services are under development.

## Output and handoff

Keep example response bodies in `output/` for Person 4. The following routes and response fields are the proposed interface.

| Route | Successful response | Dashboard use |
|---|---|---|
| `GET /runs` | Object with a `runs` array of current-run records | One row per execution |
| `GET /runs/{run_id}/history` | Object with an `events` array ordered by report time | Run timeline, including step and error code |
| `GET /alerts` | Object with an `alerts` array including resolution times | Active and resolved alerts |
| `GET /metrics` | Object with the four fields shown below | Analytics panel |

For a single running update received three seconds after it was reported, with no completed runs or failures, return:

```json
{
  "pass_rate_pct": null,
  "average_duration_seconds": null,
  "average_upload_delay_seconds": 3,
  "failure_counts_by_code": {}
}
```

## Build and verify independently

- Calculate pass rate as passed runs divided by passed plus failed runs, multiplied by 100. For completed runs with a running event, measure duration from the first running report to the terminal report. Return `null` for an average or rate with no eligible observations.
- Average upload delay across distinct accepted events using receipt time minus report time. For failure trends, count distinct failed runs per reported failure code.
- Test empty lists, unknown run IDs (404), delayed events, and a dataset with one passed and one failed run (50% pass rate). Verify an upload retry leaves all metrics unchanged.
- Give Person 4 a sample response for each route before database integration. Publish the base URL and test command when the service is runnable.
