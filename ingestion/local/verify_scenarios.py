#!/usr/bin/env python3
"""Repeatable verification checks for the ingestion pipeline.

Runs the checks from ingestion/README.md:
  * uploading the same file twice creates one event (duplicate),
  * malformed JSON creates no event (rejected, with a reason),
  * an older update with a new event ID is kept and sorts into history,
  * conflicting content under an existing event ID is flagged for review,
  * bad status / missing field / wrong file name are rejected with reasons.

Local (no AWS needed; writes output/processing_outcomes.json):
  python local/verify_scenarios.py

Against the deployed pipeline (uploads to S3, then checks DynamoDB + S3):
  python local/verify_scenarios.py --bucket <your-bucket> [--region us-east-1]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lambda_src"))
from ingest_core import InMemoryStore, plain_event, process_upload, run_key_for, to_utc_iso  # noqa: E402

OUTPUT = ROOT / "output" / "processing_outcomes.json"


def build_scenarios(unit_sn: str, run_id: str, base: datetime):
    def ev(n, minutes, status, step, progress, error_code=None):
        return {
            "event_id": f"EVT-{n:03d}", "run_id": run_id, "unit_sn": unit_sn, "environment": "lab-a",
            "reported_at": to_utc_iso(base + timedelta(minutes=minutes)), "reported_status": status,
            "step": step, "progress_pct": progress, "error_code": error_code,
        }

    def name(n):
        return f"{unit_sn}_{run_id}_EVT-{n:03d}.json"

    def body(obj):
        return (json.dumps(obj, indent=2) + "\n").encode()

    evt2 = ev(2, 1, "running", "first test stage", 0)
    bad_status = ev(6, 12, "done", "final test stage", 100)
    missing = ev(7, 13, "running", "final test stage", 67)
    del missing["reported_at"]

    # (description, file name, raw bytes, expected outcome, expected reason or None)
    return [
        ("queued update is accepted", name(1), body(ev(1, 0, "queued", "first test stage", 0)), "accepted", None),
        ("running update is accepted", name(2), body(evt2), "accepted", None),
        ("same file uploaded again is a duplicate (no new event)", name(2), body(evt2), "duplicate", "identical_retry"),
        ("malformed JSON is rejected and creates no event", name(3), b'{"event_id": "EVT-003", "run_id": ',
         "rejected", "malformed_json"),
        ("next stage update is accepted", name(3), body(ev(3, 7, "running", "second test stage", 33)), "accepted", None),
        ("older update with a new event ID is accepted (kept in history)", name(4),
         body(ev(4, 4, "running", "first test stage", 10)), "accepted", None),
        ("different content under an existing event ID is flagged", name(2),
         body(dict(evt2, reported_status="failed", error_code="POWER_FAULT")), "conflict",
         "conflicting_content_for_event_id"),
        ("failure with an error code is accepted", name(5),
         body(ev(5, 11, "failed", "second test stage", 33, "MEM_TIMEOUT")), "accepted", None),
        ("unknown status is rejected", name(6), body(bad_status), "rejected", "validation_failed"),
        ("missing reported_at is rejected", name(7), body(missing), "rejected", "validation_failed"),
        ("file name that does not match its content is rejected", f"{unit_sn}_{run_id}_EVT-999.json",
         body(ev(8, 14, "running", "final test stage", 67)), "rejected", "filename_mismatch"),
    ]


def history_order(events):
    return [e["event_id"] for e in sorted(events, key=lambda e: (e["reported_at"], e["event_id"]))]


EXPECTED_HISTORY = ["EVT-001", "EVT-002", "EVT-004", "EVT-003", "EVT-005"]


# ---------------------------------------------------------------------------

def run_local():
    unit_sn, run_id = "CT-099", "RUN-9001"
    base = datetime(2026, 11, 29, 18, 0, tzinfo=timezone.utc)
    store = InMemoryStore()
    results, ok = [], True

    for i, (desc, fname, raw, want, want_reason) in enumerate(build_scenarios(unit_sn, run_id, base), 1):
        received = base + timedelta(minutes=20, seconds=i * 3)  # deterministic receipt times
        out = process_upload(f"incoming/{fname}", raw, received, store)
        passed = out.outcome == want and (want_reason is None or out.reason == want_reason)
        ok &= passed
        results.append({"check": desc, "expected": want, "pass": passed, **out.to_dict()})

    events = [plain_event(e) for e in store.all_events() if e["run_key"] == run_key_for(unit_sn, run_id)]
    order = history_order(events)
    evt2 = next(e for e in events if e["event_id"] == "EVT-002")
    final_checks = [
        ("run has exactly 5 accepted events", len(events) == 5),
        ("history is ordered by reported_at (older EVT-004 sorts before EVT-003)", order == EXPECTED_HISTORY),
        ("duplicate kept the original received_at", evt2["received_at"] == results[1]["event"]["received_at"]),
        ("conflict did not overwrite the stored EVT-002", evt2["reported_status"] == "running"),
    ]
    for desc, passed in final_checks:
        ok &= passed
        results.append({"check": desc, "pass": passed})

    report = {
        "generated_at": to_utc_iso(datetime.now(timezone.utc)),
        "mode": "local",
        "unit_sn": unit_sn,
        "run_id": run_id,
        "all_passed": ok,
        "results": results,
        "final_history": events,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, indent=2) + "\n")
    print_summary(results, ok)
    print(f"Wrote {OUTPUT.relative_to(ROOT)}")
    return ok


def run_aws(bucket, region, wait):
    import boto3
    from boto3.dynamodb.conditions import Key

    s3 = boto3.client("s3", region_name=region)
    table = boto3.resource("dynamodb", region_name=region).Table("test_events")
    unit_sn = "CT-099"
    run_id = "RUN-" + datetime.now(timezone.utc).strftime("%m%d%H%M%S")  # fresh run each time
    base = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(minutes=15)
    scenarios = build_scenarios(unit_sn, run_id, base)
    start = datetime.now(timezone.utc)

    print(f"Uploading {len(scenarios)} files for {unit_sn} {run_id} to s3://{bucket}/incoming/ ...")
    for desc, fname, raw, want, _ in scenarios:
        s3.put_object(Bucket=bucket, Key=f"incoming/{fname}", Body=raw, ContentType="application/json")
        print(f"  {fname:<34} expect {want:<9} ({desc})")
        time.sleep(wait)  # let the Lambda finish so order (e.g. duplicate after original) is preserved
    time.sleep(wait * 2)

    items = table.query(KeyConditionExpression=Key("run_key").eq(run_key_for(unit_sn, run_id)),
                        ConsistentRead=True)["Items"]
    events = [plain_event(e) for e in items]
    ordered = table.query(IndexName="reported_at_index",
                          KeyConditionExpression=Key("run_key").eq(run_key_for(unit_sn, run_id)))["Items"]

    def records(prefix):
        resp = s3.list_objects_v2(Bucket=bucket, Prefix=prefix)
        return [o["Key"] for o in resp.get("Contents", [])
                if run_id in o["Key"] and o["LastModified"] >= start - timedelta(seconds=5)]

    rejected, review = records("rejected/"), records("review/")
    evt2 = next((e for e in events if e["event_id"] == "EVT-002"), {})
    checks = [
        ("run has exactly 5 accepted events", len(events) == 5),
        ("history (reported_at_index) is in report order", [e["event_id"] for e in ordered] == EXPECTED_HISTORY),
        ("conflict did not overwrite EVT-002", evt2.get("reported_status") == "running"),
        ("4 rejection records written under rejected/", len(rejected) == 4),
        ("1 conflict record written under review/", len(review) == 1),
    ]
    results = [{"check": d, "pass": p} for d, p in checks]
    ok = all(p for _, p in checks)
    print_summary(results, ok)
    print("Rejection records:", *rejected, sep="\n  ")
    print("Review records:", *review, sep="\n  ")
    print("CloudWatch log group: /aws/lambda/cmpe272-ingestion (one JSON line per upload)")
    return ok


def print_summary(results, ok):
    for r in results:
        print(f"  [{'PASS' if r['pass'] else 'FAIL'}] {r['check']}")
    print("ALL CHECKS PASSED" if ok else "SOME CHECKS FAILED")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--bucket", help="run against the deployed pipeline in this bucket")
    p.add_argument("--region")
    p.add_argument("--wait", type=float, default=3.0, help="seconds between uploads in AWS mode")
    args = p.parse_args(argv)
    ok = run_aws(args.bucket, args.region, args.wait) if args.bucket else run_local()
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
