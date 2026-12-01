#!/usr/bin/env python3
"""Status-file generator for fictional test stations (Person 1).

Each time a fictional station reports an update, one JSON file is created,
named <unit_sn>_<run_id>_<event_id>.json. Every unit runs a simple 3-stage
test ("first test stage" -> "second test stage" -> "final test stage"); a
unit only moves to the next stage if the current one passes. A run can
pass, fail at a stage (with an error code), or stall (stop reporting).

Examples
--------
  # 5 units, 2 runs each, written to ingestion/input/generated/
  python generator/generate_status_files.py batch --units 5 --runs-per-unit 2

  # Same, and upload each file to S3 (incoming/) in chronological order
  python generator/generate_status_files.py batch --units 3 --upload-bucket MY_BUCKET

  # Live demo: upload one update every 10 s with reported_at = real time
  python generator/generate_status_files.py batch --units 2 --upload-bucket MY_BUCKET --live --interval 10

  # Hand-craft one update (e.g. resume a stalled run during the demo)
  python generator/generate_status_files.py one --unit CT-007 --run RUN-1042 --event EVT-004 \
      --status running --step "second test stage" --progress 33 --upload-bucket MY_BUCKET
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lambda_src"))
from ingest_core import TEST_STEPS, expected_filename, parse_timestamp, to_utc_iso  # noqa: E402

DEFAULT_OUT = HERE.parent / "input" / "generated"

# Plausible station error codes for each stage.
ERROR_CODES = {
    "first test stage": ["POWER_FAULT", "BOOT_TIMEOUT"],
    "second test stage": ["MEM_TIMEOUT", "THERMAL_LIMIT"],
    "final test stage": ["IO_ERROR", "CHECKSUM_MISMATCH"],
}
STAGE_PROGRESS = {step: round(i * 100 / len(TEST_STEPS)) for i, step in enumerate(TEST_STEPS)}  # 0, 33, 67


def make_event(unit_sn, run_id, n, reported_at, status, step, progress, error_code=None, environment="lab-a"):
    return {
        "event_id": f"EVT-{n:03d}",
        "run_id": run_id,
        "unit_sn": unit_sn,
        "environment": environment,
        "reported_at": to_utc_iso(reported_at),
        "reported_status": status,
        "step": step,
        "progress_pct": progress,
        "error_code": error_code,
    }


def simulate_run(rng, unit_sn, run_id, start, step_minutes, outcome=None, environment="lab-a"):
    """Return (events, run_end_time, outcome_description)."""
    if outcome is None:
        outcome = rng.choices(["pass", "fail", "stall"], weights=[0.5, 0.3, 0.2])[0]
    stop_stage = rng.randrange(len(TEST_STEPS)) if outcome in ("fail", "stall") else None

    events, t, n = [], start, 1

    def jitter():
        return timedelta(seconds=rng.randint(0, 59))

    events.append(make_event(unit_sn, run_id, n, t, "queued", TEST_STEPS[0], 0, environment=environment))
    t += timedelta(minutes=1)

    for i, step in enumerate(TEST_STEPS):
        n += 1
        events.append(make_event(unit_sn, run_id, n, t, "running", step, STAGE_PROGRESS[step], environment=environment))
        t += timedelta(minutes=step_minutes) + jitter()
        if i == stop_stage and outcome == "fail":
            n += 1
            code = rng.choice(ERROR_CODES[step])
            events.append(make_event(unit_sn, run_id, n, t, "failed", step, STAGE_PROGRESS[step], code, environment))
            return events, t, f"failed at {step} ({code})"
        if i == stop_stage and outcome == "stall":
            return events, t, f"stalled during {step} (no further updates)"

    n += 1
    events.append(make_event(unit_sn, run_id, n, t, "passed", TEST_STEPS[-1], 100, environment=environment))
    return events, t, "passed all 3 stages"


def write_event(event, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / expected_filename(event["unit_sn"], event["run_id"], event["event_id"])
    path.write_text(json.dumps(event, indent=2) + "\n")
    return path


def upload(s3, bucket, prefix, event) -> str:
    key = prefix + expected_filename(event["unit_sn"], event["run_id"], event["event_id"])
    s3.put_object(Bucket=bucket, Key=key, Body=(json.dumps(event, indent=2) + "\n").encode(),
                  ContentType="application/json")
    return key


def s3_client(region):
    import boto3  # only needed when uploading
    return boto3.client("s3", region_name=region) if region else boto3.client("s3")


def cmd_batch(args):
    rng = random.Random(args.seed)
    start = parse_timestamp(args.start) if args.start != "now" else datetime.now(timezone.utc)
    run_counter = args.first_run
    all_events, summary = [], []

    for u in range(args.units):
        unit_sn = f"{args.unit_prefix}-{args.first_unit + u:03d}"
        t = start + timedelta(minutes=u)  # stagger stations
        for _ in range(args.runs_per_unit):
            run_id = f"RUN-{run_counter}"
            run_counter += 1
            events, end, desc = simulate_run(rng, unit_sn, run_id, t, args.step_minutes, environment=args.environment)
            all_events.extend(events)
            summary.append({"unit_sn": unit_sn, "run_id": run_id, "events": len(events), "result": desc})
            t = end + timedelta(minutes=2 if "stalled" not in desc else 15)

    all_events.sort(key=lambda e: (e["reported_at"], e["unit_sn"], e["run_id"], e["event_id"]))

    out_dir = Path(args.out)
    if not args.no_write:
        for ev in all_events:
            write_event(ev, out_dir)
        (out_dir / "manifest.json").write_text(json.dumps(
            {"generated_at": to_utc_iso(datetime.now(timezone.utc)), "seed": args.seed,
             "runs": summary,
             "upload_order": [expected_filename(e["unit_sn"], e["run_id"], e["event_id"]) for e in all_events]},
            indent=2) + "\n")

    for s in summary:
        print(f"{s['unit_sn']} {s['run_id']}: {s['events']} updates, {s['result']}")
    if not args.no_write:
        print(f"Wrote {len(all_events)} status files to {out_dir}")

    if args.upload_bucket:
        s3 = s3_client(args.region)
        for i, ev in enumerate(all_events):
            if args.live:
                ev = dict(ev, reported_at=to_utc_iso(datetime.now(timezone.utc)))
            key = upload(s3, args.upload_bucket, args.prefix, ev)
            print(f"uploaded s3://{args.upload_bucket}/{key}  [{ev['reported_status']} / {ev['step']}]")
            if args.interval and i < len(all_events) - 1:
                time.sleep(args.interval)


def cmd_one(args):
    reported_at = datetime.now(timezone.utc) if args.reported_at == "now" else parse_timestamp(args.reported_at)
    ev = {
        "event_id": args.event, "run_id": args.run, "unit_sn": args.unit, "environment": args.environment,
        "reported_at": to_utc_iso(reported_at), "reported_status": args.status, "step": args.step,
        "progress_pct": args.progress, "error_code": args.error_code,
    }
    path = write_event(ev, Path(args.out))
    print(f"Wrote {path}")
    if args.upload_bucket:
        key = upload(s3_client(args.region), args.upload_bucket, args.prefix, ev)
        print(f"uploaded s3://{args.upload_bucket}/{key}")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("--out", default=str(DEFAULT_OUT), help="output folder (default: input/generated)")
        sp.add_argument("--environment", default="lab-a")
        sp.add_argument("--upload-bucket", help="also upload each file to this S3 bucket")
        sp.add_argument("--prefix", default="incoming/", help="S3 key prefix that triggers the Lambda")
        sp.add_argument("--region", help="AWS region (default: your AWS config)")

    b = sub.add_parser("batch", help="simulate several units and runs")
    common(b)
    b.add_argument("--units", type=int, default=3)
    b.add_argument("--runs-per-unit", type=int, default=1)
    b.add_argument("--unit-prefix", default="CT")
    b.add_argument("--first-unit", type=int, default=7, help="first unit number (default 7 -> CT-007)")
    b.add_argument("--first-run", type=int, default=1042, help="first run number (default 1042 -> RUN-1042)")
    b.add_argument("--start", default="2026-11-29T18:00:00Z", help='first report time, or "now"')
    b.add_argument("--step-minutes", type=int, default=5, help="minutes each stage takes")
    b.add_argument("--seed", type=int, default=272, help="random seed (same seed = same files)")
    b.add_argument("--live", action="store_true", help="when uploading, set reported_at to the real upload time")
    b.add_argument("--interval", type=float, default=0, help="seconds to wait between uploads")
    b.add_argument("--no-write", action="store_true", help="don't write local files")
    b.set_defaults(func=cmd_batch)

    o = sub.add_parser("one", help="create a single status update")
    common(o)
    o.add_argument("--unit", required=True)
    o.add_argument("--run", required=True)
    o.add_argument("--event", required=True)
    o.add_argument("--status", required=True, choices=["queued", "running", "passed", "failed"])
    o.add_argument("--step", required=True, help='e.g. "first test stage"')
    o.add_argument("--progress", type=int)
    o.add_argument("--error-code")
    o.add_argument("--reported-at", default="now")
    o.set_defaults(func=cmd_one)

    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
