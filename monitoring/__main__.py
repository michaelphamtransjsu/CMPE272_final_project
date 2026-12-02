"""Replay accepted station events and explicit UTC stale checks."""

import argparse
import json
import os
from datetime import datetime, timedelta
from pathlib import Path

from .rules import (
    DEFAULT_TIMEOUT_SECONDS,
    AcceptedEvent,
    Alert,
    Change,
    Run,
    apply_event,
    check_stale,
    parse_timestamp,
    timeout_from_seconds,
)

MONITORING_DIR = Path(__file__).resolve().parent


class LocalMonitor:
    def __init__(self) -> None:
        self.runs: dict[tuple[str, str], Run] = {}
        self.alerts: dict[str, Alert] = {}

    def apply(self, record: dict) -> None:
        event = AcceptedEvent.from_record(record)
        if event is None:
            return
        current = self.runs.get((event.unit_id, event.run_id))
        self._save(apply_event(current, event))

    def check(self, now: datetime, timeout: timedelta) -> None:
        for run in self.runs.values():
            self._save(check_stale(run, now, timeout))

    def _save(self, change: Change | None) -> None:
        if change is None:
            return
        if change.resolution is not None:
            resolution = change.resolution
            self.alerts[resolution.alert_id]["resolved_at"] = resolution.resolved_at
        if change.opened_alert is not None:
            self.alerts[change.opened_alert["alert_id"]] = change.opened_alert
        run = change.run
        self.runs[(run.unit_id, run.run_id)] = run

    def write_snapshot(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        runs = [run.public_record() for _, run in sorted(self.runs.items())]
        alerts = sorted(self.alerts.values(), key=lambda alert: alert["alert_id"])
        for filename, payload in (
            ("current_runs.json", {"runs": runs}),
            ("alerts.json", {"alerts": alerts}),
        ):
            (directory / filename).write_text(
                json.dumps(payload, indent=2) + "\n", encoding="utf-8"
            )


def replay(fixture: Path, output: Path, timeout: timedelta) -> None:
    records = json.loads(fixture.read_text(encoding="utf-8"))
    if isinstance(records, dict):
        records = [records]
    if not isinstance(records, list):
        raise ValueError("fixture must contain an accepted event or an array of replay records")

    monitor = LocalMonitor()
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("each replay record must be a JSON object")
        if "check_at" in record:
            monitor.check(parse_timestamp(record["check_at"]), timeout)
            if "snapshot" in record:
                snapshot = record["snapshot"]
                if not isinstance(snapshot, str) or not snapshot.isidentifier():
                    raise ValueError("snapshot must be a directory name such as during_stall")
                monitor.write_snapshot(output / snapshot)
        else:
            monitor.apply(record)
    monitor.write_snapshot(output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "fixture", nargs="?", type=Path, default=MONITORING_DIR / "input/demo_events.json"
    )
    parser.add_argument(
        "--timeout-seconds",
        type=timeout_from_seconds,
        default=os.environ.get("STALE_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT_SECONDS)),
        help="positive stale timeout, defaults to STALE_TIMEOUT_SECONDS or 600",
    )
    args = parser.parse_args()
    try:
        replay(args.fixture, MONITORING_DIR / "output", args.timeout_seconds)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()
