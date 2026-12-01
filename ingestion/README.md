# Status-file ingestion · Person 1

## Objective

Turn each valid station upload into one timestamped event the rest of the platform can trust. Person 1 owns synthetic file generation, validation, duplicate handling, event storage, the S3-to-Lambda upload path, and the S3 bucket and three DynamoDB tables the team shares.

```
generator ──► s3://<bucket>/incoming/<unit_sn>_<run_id>_<event_id>.json
                         │  (ObjectCreated trigger)
                         ▼
              Lambda cmpe272-ingestion ── validate, add received_at
                 │            │                    │
       accepted  ▼   rejected ▼          conflict  ▼
     DynamoDB test_events   s3://…/rejected/    s3://…/review/
          │ (stream)
          ▼
   Person 2 (monitoring) ──► current_runs, alerts ──► Person 3 (API) ──► Person 4 (dashboard)
```

## Folder layout

| Path | What it is |
|---|---|
| `generator/generate_status_files.py` | Creates one JSON status file per station update and can upload them to S3 |
| `lambda_src/ingest_core.py` | Validation, duplicate/conflict handling. No AWS code, so it runs locally and in Lambda |
| `lambda_src/lambda_function.py` | S3-triggered Lambda handler that writes to DynamoDB, records rejections and logs outcomes |
| `infra/aws_setup.py` | `setup` / `status` / `teardown` for the bucket, 3 tables, Lambda and trigger |
| `local/run_local.py` | Processes a folder of status files locally with the same logic |
| `local/verify_scenarios.py` | Repeatable checks for duplicates, malformed JSON, late events and conflicts (local or AWS) |
| `tests/` | pytest suite (AWS parts use moto, so no account is needed) |
| `input/samples/` | The RUN-1042 example station file |
| `input/generated/` | 29 generated files: 4 units × 2 runs, with passes, failures and stalls |
| `output/accepted_event.json` | **The accepted-event record for Persons 2 and 3** |
| `output/accepted_events_sample.json` | All 29 generated files after ingestion (realistic test data) |
| `output/processing_outcomes.json` | Results of every verification check |

## Quick start

```bash
cd ingestion
pip install -r requirements-dev.txt

python -m pytest -q                         # 30 tests, no AWS needed (CI test command)
python local/verify_scenarios.py            # README checks -> output/processing_outcomes.json
python generator/generate_status_files.py batch --units 4 --runs-per-unit 2
python local/run_local.py                   # -> output/accepted_events_sample.json
```

## Deploy to AWS

Requires AWS credentials (`aws configure`, or paste the AWS Academy session credentials into `~/.aws/credentials`).

```bash
python infra/aws_setup.py setup --region us-east-1   # bucket + 3 tables + Lambda + trigger
python infra/aws_setup.py status
```

`setup` is safe to re-run. It also redeploys the Lambda code. It writes `aws_config.json` with the bucket name, table keys and stream ARN, which you can share with the team because it contains no secrets. In AWS Academy it automatically uses the existing `LabRole`. Elsewhere it creates a least-privilege role, or you can pass `--role-arn`.

```bash
BUCKET=$(python -c "import json;print(json.load(open('aws_config.json'))['bucket'])")

# Upload generated files (they trigger the Lambda)
python generator/generate_status_files.py batch --units 3 --upload-bucket $BUCKET

# Live demo: one update every 10 s with real timestamps
python generator/generate_status_files.py batch --units 2 --upload-bucket $BUCKET --live --interval 10

# One hand-made update (e.g. resume a stalled run)
python generator/generate_status_files.py one --unit CT-007 --run RUN-1042 --event EVT-004 \
    --status running --step "second test stage" --progress 33 --upload-bucket $BUCKET

# Run the verification checks against the deployed pipeline
python local/verify_scenarios.py --bucket $BUCKET

python infra/aws_setup.py teardown --yes             # delete everything when done
```

Outcomes are logged as one JSON line per upload in CloudWatch log group `/aws/lambda/cmpe272-ingestion`. Rejected uploads get a reason record under `rejected/`, and conflicting uploads get one under `review/`.

## Status file (station input)

File name: `<unit_sn>_<run_id>_<event_id>.json`, for example `CT-007_RUN-1042_EVT-002.json`.

```json
{
  "event_id": "EVT-002",
  "run_id": "RUN-1042",
  "unit_sn": "CT-007",
  "environment": "lab-a",
  "reported_at": "2026-11-28T18:02:00Z",
  "reported_status": "running",
  "step": "first test stage",
  "progress_pct": 0,
  "error_code": null
}
```

| Field | Rule |
|---|---|
| `event_id`, `run_id`, `unit_sn` | Required. Letters, digits and dashes only. `event_id` is unique within a run and stays the same on retry |
| `reported_status` | Required. `queued`, `running`, `passed` or `failed` (monitoring infers `stalled`) |
| `step` | Required. The generator uses `first test stage`, `second test stage` and `final test stage` |
| `reported_at` | Required. ISO 8601 or `2026-11-28 18:02:00` (treated as UTC). Stored as `YYYY-MM-DDTHH:MM:SSZ`. Rejected if more than 5 minutes in the future |
| `progress_pct` | Optional integer from 0 to 100 (generator: 0 / 33 / 67 / 100) |
| `error_code` | Optional, e.g. `MEM_TIMEOUT`. The generator sets it on every `failed` update |
| `environment` | Optional, e.g. `lab-a` |
| `unit_id` | Accepted as an alias for `unit_sn` and preserved if sent |

Test flow: `queued` → `running` for each stage in order → `passed` after the final stage, **or** `failed` at a stage (with `error_code`), **or** no further updates (a stall). A unit never moves to the next stage unless the current one passes.

## Accepted event (handoff to Persons 2 and 3)

All input fields are preserved, missing optional fields are filled with `null`, and the platform adds:

- `received_at`: UTC time S3 first received the upload. A retry keeps the original value.
- `run_key`: `"<unit_sn>#<run_id>"`, the table's partition key.

See [`output/accepted_event.json`](output/accepted_event.json):

```json
{
  "event_id": "EVT-002",
  "run_id": "RUN-1042",
  "unit_sn": "CT-007",
  "environment": "lab-a",
  "reported_at": "2026-11-28T18:02:00Z",
  "reported_status": "running",
  "step": "first test stage",
  "progress_pct": 0,
  "error_code": null,
  "received_at": "2026-11-28T18:02:03Z",
  "run_key": "CT-007#RUN-1042"
}
```

## DynamoDB tables (created by Person 1)

All tables use provisioned capacity of 5 read and 5 write units, plus 5/5 for the alerts GSI. That totals 20 of the 25 units in DynamoDB's Always Free tier, so table requests cost $0. Any new table or GSI must stay inside the remaining 5/5, or it will be billed.

| Table | Keys | Written by | Read by | Notes |
|---|---|---|---|---|
| `test_events` | PK `run_key`, SK `event_id` | Person 1 | Persons 2, 3 | LSI `reported_at_index` (`run_key`, `reported_at`) returns a run's history in report order. Stream `NEW_IMAGE` lets Person 2 trigger on every accepted event |
| `current_runs` | PK `unit_id`, SK `run_id` | Person 2 | Person 3 | One row per unit and test attempt. Keyed by `unit_id` to match `monitoring/aws.py`, which takes `unit_id` from each event's `unit_sn` |
| `alerts` | PK `alert_id` | Person 2 | Person 3 | GSI `run_index` (`run_key`, `opened_at`) |

Person 3, history for one run: `Query(IndexName="reported_at_index", KeyConditionExpression=Key("run_key").eq("CT-007#RUN-1042"))`.

## Processing outcomes

| Outcome | When | Effect |
|---|---|---|
| `accepted` | Valid and new | One item written to `test_events` |
| `duplicate` | Same unit, run and event ID with identical content | Nothing written. The original `received_at` is kept |
| `conflict` | Same unit, run and event ID with different content | Not stored. Reason record goes to `review/` for a human |
| `rejected` | Malformed JSON, failed validation, file name not matching its content, or file over 64 KB | Not stored. Reason record goes to `rejected/` |

Verified checks (`output/processing_outcomes.json`): uploading the example twice creates one event, malformed JSON creates none, an older update with a new ID stays in history in the right order, and a conflict never overwrites the stored event.
