# Monitoring and alerts · Person 2

## Objective

Determine the current state of each test run and generate actionable failure and stall alerts. Own the event handler, periodic stale-run check, threshold configuration, and stored run and alert records.

## Input

An accepted event from Person 1 includes `unit_sn`, `run_id`, and `run_key` in the form `unit_sn#run_id`. Ingestion adds `received_at` when it first receives the upload. [Ingestion README](../ingestion/README.md)

```json
{
  "event_id": "EVT-002",
  "run_id": "RUN-1042",
  "unit_sn": "CT-007",
  "environment": "lab-a",
  "reported_at": "2026-11-28T18:02:00Z",
  "reported_status": "running",
  "step": "memory_check",
  "progress_pct": 40,
  "error_code": null,
  "received_at": "2026-11-28T18:02:03Z",
  "run_key": "CT-007#RUN-1042"
}
```

Monitoring uses that serial as `unit_id` in its run records. Replay also accepts `unit_id` from existing fixtures. If both fields are present, they must agree. Ingestion owns the accepted event history, including delayed reports.

## Monitoring rules

- Each `(unit_id, run_id)` identifies one attempt. A `passed` or `failed` report ends that attempt. A retest gets a new `run_id`.
- Event processing and stale checks skip CT-099.
- While an attempt is open, reports advance it by `reported_at` as a UTC instant, with the lexicographically larger `event_id` winning a tie. The latest applicable event supplies the stored step and `last_received_at`.
- A failure opens one `test_failed` alert at the receipt time and carries the reported step and error code. The failure alert belongs to the failed attempt.
- A clock check opens one `missing_update` alert when a running attempt has been silent for at least the timeout. Repeated checks reuse the alert and its original `opened_at`. A fresh report resolves it at the later of its receipt time and the alert's opening time, which accounts for a scheduler invocation racing the stream. A new silence interval can open a new alert.

## Output and handoff

Give Person 3 these files after the demo.

- The `runs` array includes completed attempts. Its records have `unit_id`, `run_id`, `state`, `step`, `last_reported_at`, `last_received_at`, and `last_event_id`. [current_runs.json](output/current_runs.json)
- The `alerts` array includes resolved alerts. Its records have `alert_id`, `run_id`, `reason`, `opened_at`, and `resolved_at`. A `test_failed` record also has `step` and `error_code`. [alerts.json](output/alerts.json)

## Local demo and tests

From the repository root, run the demo with Python 3.11 or newer. Replay and the core rules use the standard library.

```bash
python3 -B -m monitoring --timeout-seconds 600
cat monitoring/output/during_stall/{current_runs,alerts}.json
cat monitoring/output/{current_runs,alerts}.json
```

CT-007 fails RUN-1042 at `memory_check` and passes its retest RUN-1043. CT-008 stalls in RUN-1044 at 18:15:03 UTC. The check at 18:16:00 UTC leaves the same alert open in `output/during_stall/`. The report received at 18:17:03 UTC puts CT-008 back in `running` at `post_network_check` and resolves that alert in `output/`. [Demo fixture](input/demo_events.json)

To replay your own fixture, pass its path as the argument to `python3 -B -m monitoring`. The file can contain one accepted event or an array in delivery order. In an array, use a record like `{"check_at": "2026-11-28T18:15:03Z"}` for each clock check. Add `"snapshot": "during_stall"` to a check to write a copy in the named output subdirectory. Set `--timeout-seconds` or the `STALE_TIMEOUT_SECONDS` environment variable to a positive integer. The default is 600 seconds.

Run the full suite with the Moto DynamoDB emulator. The emulator uses local test credentials.

```bash
monitoring_test_env="$(mktemp -d)"
python3 -m venv "$monitoring_test_env"
"$monitoring_test_env/bin/python" -m pip install -r monitoring/requirements-test.txt
"$monitoring_test_env/bin/python" -B -m unittest discover -s monitoring/tests -v
```

Running `python3 -B -m unittest discover -s monitoring/tests -v` without Moto runs the local rules and demo tests and skips the AWS adapter tests.

## AWS deployment

The deployed tables in `us-west-1` use the following String keys. Person 1's latest AWS config identifies the `current_runs` partition key as `unit_id`. [Deployed config](https://github.com/michaelphamtransjsu/CMPE272_final_project/blob/4c3582a/ingestion/aws_config.json#L7-L21)

| Table | Partition key | Sort key |
| --- | --- | --- |
| `test_events` | `run_key` | `event_id` |
| `current_runs` | `unit_id` | `run_id` |
| `alerts` | `alert_id` | None |

The current-run table stores `stall_opened_at` while an attempt is stalled so that a concurrent stream update can resolve its alert. DynamoDB alert items store `unit_id` and `run_key`. The `run_index` GSI uses `(run_key, opened_at)`. Resolution keeps the original `opened_at` and adds `run_key` if an older alert lacks it. Use the handoff fields above for the local API responses.

1. Build a zip with `monitoring/` at the archive root. Use it for two Python 3.12 Lambda functions. The runtime provides Boto3. [AWS Python deployment packaging](https://docs.aws.amazon.com/lambda/latest/dg/python-package.html)

   ```bash
   python3 - <<'PY'
   from zipfile import ZIP_DEFLATED, ZipFile

   with ZipFile("monitoring/monitoring-lambda.zip", "w", ZIP_DEFLATED) as archive:
       for name in ("__init__.py", "rules.py", "aws.py"):
           archive.write(f"monitoring/{name}")
   PY
   ```

2. Set the stream function handler to `monitoring.aws.stream_handler`. Map Person 1's stream with a new image view (`NEW_IMAGE` or `NEW_AND_OLD_IMAGES`) and enable `ReportBatchItemFailures`. The handler reads accepted-event fields directly from the `INSERT` record's `NewImage`. [DynamoDB partial batch responses](https://docs.aws.amazon.com/lambda/latest/dg/services-ddb-batchfailurereporting.html)
3. Set the scheduled function handler to `monitoring.aws.stale_handler`. Invoke it through EventBridge Scheduler, for example with `rate(1 minute)`, and give the scheduler role permission to invoke the function. [AWS Lambda scheduling](https://docs.aws.amazon.com/lambda/latest/dg/with-eventbridge-scheduler.html)
4. Set `CURRENT_RUNS_TABLE` and `ALERTS_TABLE` if the tables use different names, and `STALE_TIMEOUT_SECONDS` on the scheduled function if changing the timeout. Give both functions CloudWatch Logs, `dynamodb:GetItem` and `dynamodb:PutItem` on current runs, and `dynamodb:PutItem` on alerts. Give the stream role stream read permissions and `dynamodb:UpdateItem` on alerts. Give the scheduled role `dynamodb:Scan` on current runs. Keep both tables in the same account and Region for transactions. [DynamoDB transaction permissions](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis-iam.html)
5. In AWS, verify the accepted event image and permissions, exercise a stream retry, and let the live schedule open and then resolve a missing-update alert after a new upload. The Moto suite exercises `NEW_IMAGE` deliveries, `run_index` queries, partial batch responses, paginated stale checks, and both orders of a scheduler/stream write race.
