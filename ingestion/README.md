# Status-file ingestion · Person 1

## Objective

Turn each valid station upload into one timestamped event the rest of the platform can trust. Own synthetic file generation, validation, duplicate handling, event storage, and the S3-to-Lambda upload path.

## Input

Use `input/` for synthetic station files. Start with this running update for fictional unit CT-007. Each execution has one run ID. Each distinct update has its own event ID, which stays the same on retry.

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
  "error_code": null
}
```

## Output and handoff

For an accepted upload, preserve the input fields and add `received_at`, the UTC time the platform first received the upload. Keep the expected event in `output/accepted_event.json`. Person 2 reads accepted events to determine run health. Person 3 reads them for history, duration, and upload-delay calculations.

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

## Build and verify independently

1. Write a parser that accepts station states `queued`, `running`, `passed`, and `failed`. Validate required identifiers, timestamps, status, and progress range. Let monitoring infer stalls.
2. Store accepted events by unique event ID. Handle a repeated identical upload as a duplicate. Flag conflicting content under the same ID for review. Record rejected uploads with a reason.
3. Exercise the parser locally, then connect the S3 upload trigger to the same processing logic in Lambda. Log the upload identifier and outcome.
4. Verify that uploading the example twice creates one event, malformed JSON creates none, and an older update with a new ID remains available in history. Deliver the sample files and processing outcomes so teammates can repeat these checks.
