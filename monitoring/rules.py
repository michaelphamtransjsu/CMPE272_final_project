"""State transitions shared by local replay and Lambda."""

import json
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from typing import NotRequired, TypedDict

DEFAULT_TIMEOUT_SECONDS = 600
IGNORED_UNIT_ID = "CT-099"
STATION_STATES = {"queued", "running", "passed", "failed"}
TERMINAL_STATES = {"passed", "failed"}


def parse_timestamp(value: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError("timestamps must be ISO 8601 strings with a UTC offset")
    instant = datetime.fromisoformat(value)
    if instant.tzinfo is None:
        raise ValueError("timestamps must include a UTC offset")
    return instant.astimezone(timezone.utc)


def utc_timestamp(instant: datetime) -> str:
    return instant.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def timeout_from_seconds(value: str | int) -> timedelta:
    seconds = int(value)
    if seconds <= 0:
        raise ValueError("stale timeout must be a positive number of seconds")
    return timedelta(seconds=seconds)


def run_key_for(unit_id: str, run_id: str) -> str:
    return f"{unit_id}#{run_id}"


@dataclass(frozen=True)
class AcceptedEvent:
    unit_id: str
    run_id: str
    event_id: str
    reported_status: str
    step: str | None
    reported_at: str
    received_at: str
    error_code: str | None

    @classmethod
    def from_record(cls, record: dict) -> "AcceptedEvent | None":
        unit_id = record.get("unit_sn", record.get("unit_id"))
        if unit_id == IGNORED_UNIT_ID:
            return None

        run_id = record.get("run_id")
        event_id = record.get("event_id")
        for field, value in (
            ("unit_id", unit_id),
            ("run_id", run_id),
            ("event_id", event_id),
        ):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field} must be a nonempty string")
        if "unit_id" in record and record["unit_id"] != unit_id:
            raise ValueError("unit_sn and unit_id must agree when both are present")
        if "run_key" in record and record["run_key"] != run_key_for(unit_id, run_id):
            raise ValueError("run_key must match the unit serial and run_id")

        status = record["reported_status"]
        if not isinstance(status, str) or status not in STATION_STATES:
            raise ValueError(f"invalid station status {status!r}")
        step = record["step"]
        error_code = record.get("error_code")
        for field, value in (("step", step), ("error_code", error_code)):
            if value is not None and not isinstance(value, str):
                raise ValueError(f"{field} must be a string or null")
        parse_timestamp(record["reported_at"])
        parse_timestamp(record["received_at"])
        return cls(
            unit_id=unit_id,
            run_id=run_id,
            event_id=event_id,
            reported_status=status,
            step=step,
            reported_at=record["reported_at"],
            received_at=record["received_at"],
            error_code=error_code,
        )


@dataclass(frozen=True)
class Run:
    unit_id: str
    run_id: str
    state: str
    step: str | None
    last_reported_at: str
    last_received_at: str
    last_event_id: str
    stall_opened_at: str | None = None

    def public_record(self) -> dict:
        record = asdict(self)
        del record["stall_opened_at"]
        return record


class Alert(TypedDict):
    alert_id: str
    run_id: str
    reason: str
    opened_at: str
    resolved_at: str | None
    step: NotRequired[str | None]
    error_code: NotRequired[str | None]


@dataclass(frozen=True)
class Resolution:
    alert_id: str
    resolved_at: str


@dataclass(frozen=True)
class Change:
    run: Run
    opened_alert: Alert | None = None
    resolution: Resolution | None = None


def alert_id(run: Run, reason: str) -> str:
    identity = (run.unit_id, run.run_id, reason, run.last_event_id)
    digest = sha256(json.dumps(identity, separators=(",", ":")).encode()).hexdigest()
    return f"ALT-{digest}"


def apply_event(current: Run | None, event: AcceptedEvent) -> Change | None:
    if current is not None:
        if current.state in TERMINAL_STATES or event.event_id == current.last_event_id:
            return None
        incoming = (parse_timestamp(event.reported_at), event.event_id)
        stored = (parse_timestamp(current.last_reported_at), current.last_event_id)
        if incoming <= stored:
            return None

    run = Run(
        unit_id=event.unit_id,
        run_id=event.run_id,
        state=event.reported_status,
        step=event.step,
        last_reported_at=event.reported_at,
        last_received_at=event.received_at,
        last_event_id=event.event_id,
    )

    resolution = None
    if current is not None and current.stall_opened_at is not None:
        # The scheduler can commit while a newer accepted report is still in the stream.
        resolved_at = max(
            parse_timestamp(event.received_at),
            parse_timestamp(current.stall_opened_at),
        )
        resolution = Resolution(alert_id(current, "missing_update"), utc_timestamp(resolved_at))

    failure: Alert | None = None
    if run.state == "failed":
        failure = {
            "alert_id": alert_id(run, "test_failed"),
            "run_id": run.run_id,
            "reason": "test_failed",
            "opened_at": event.received_at,
            "resolved_at": None,
            "step": event.step,
            "error_code": event.error_code,
        }
    return Change(run, opened_alert=failure, resolution=resolution)


def check_stale(
    current: Run | None, now: datetime, timeout: timedelta
) -> Change | None:
    if current is None or current.state != "running" or current.unit_id == IGNORED_UNIT_ID:
        return None
    if now - parse_timestamp(current.last_received_at) < timeout:
        return None

    opened_at = utc_timestamp(now)
    alert: Alert = {
        "alert_id": alert_id(current, "missing_update"),
        "run_id": current.run_id,
        "reason": "missing_update",
        "opened_at": opened_at,
        "resolved_at": None,
    }
    run = replace(current, state="stalled", stall_opened_at=opened_at)
    return Change(run, opened_alert=alert)
