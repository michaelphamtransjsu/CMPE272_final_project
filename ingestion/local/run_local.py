#!/usr/bin/env python3
"""Process status files locally with the same logic the Lambda uses.

No AWS account needed. Accepted events are written as a JSON list that
mirrors the DynamoDB test_events items, so Persons 2 and 3 can build
against realistic data.

  python local/run_local.py                         # input/generated -> output/accepted_events_sample.json
  python local/run_local.py --in input/samples --out /tmp/events.json --upload-delay 3
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lambda_src"))
from ingest_core import InMemoryStore, parse_timestamp, plain_event, process_upload  # noqa: E402


def upload_order(folder: Path) -> list[Path]:
    manifest = folder / "manifest.json"
    if manifest.exists():
        return [folder / n for n in json.loads(manifest.read_text())["upload_order"]]
    return sorted(p for p in folder.glob("*.json") if p.name != "manifest.json")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--in", dest="inp", default=str(ROOT / "input" / "generated"))
    p.add_argument("--out", default=str(ROOT / "output" / "accepted_events_sample.json"))
    p.add_argument("--upload-delay", type=float, default=3,
                   help="simulated seconds between reported_at and received_at")
    args = p.parse_args(argv)

    store, outcomes = InMemoryStore(), []
    for path in upload_order(Path(args.inp)):
        raw = path.read_bytes()
        try:
            reported = parse_timestamp(json.loads(raw)["reported_at"])
        except Exception:  # malformed file: receipt time doesn't matter
            reported = parse_timestamp("2026-11-29T18:00:00Z")
        out = process_upload(f"incoming/{path.name}", raw, reported + timedelta(seconds=args.upload_delay), store)
        outcomes.append(out)
        print(f"{out.outcome:<9} {path.name}" + (f"  ({out.reason})" if out.reason and out.outcome != "accepted" else ""))

    events = [plain_event(e) for e in store.all_events()]
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps({"events": events}, indent=2) + "\n")
    counts = {k: sum(o.outcome == k for o in outcomes) for k in ("accepted", "duplicate", "conflict", "rejected")}
    print(f"{counts} -> {args.out}")


if __name__ == "__main__":
    main()
