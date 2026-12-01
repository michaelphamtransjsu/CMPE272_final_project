"""Core ingestion logic for Person 1 (status-file ingestion).

This module has no AWS dependency, so the exact same code runs:
  * inside the S3-triggered Lambda (lambda_function.py), and
  * locally (local/run_local.py) against a JSON-file store.

Pipeline for one upload:
  raw bytes -> parse JSON -> validate fields -> check file name
            -> normalize + add received_at -> store by (unit_sn, run_id, event_id)
            -> outcome: accepted | duplicate | conflict | rejected
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Optional, Protocol

# ---------------------------------------------------------------------------
# Data contract (shared with Persons 2, 3 and 4)
# ---------------------------------------------------------------------------

ALLOWED_STATUSES = ("queued", "running", "passed", "failed")

# The simple 3-stage test from the project layout. Steps are validated as
# non-empty strings (not restricted to this list) so teammates' own examples
# such as "memory_check" still pass; the generator uses these three stages.
TEST_STEPS = ("first test stage", "second test stage", "final test stage")

REQUIRED_FIELDS = ("event_id", "run_id", "unit_sn", "reported_status", "step", "reported_at")
OPTIONAL_FIELDS = ("unit_id", "environment", "progress_pct", "error_code")
ALLOWED_FIELDS = set(REQUIRED_FIELDS) | set(OPTIONAL_FIELDS)

# Order of keys in a stored/handed-off event.
EVENT_KEY_ORDER = (
    "event_id",
    "run_id",
    "unit_sn",
    "unit_id",
    "environment",
    "reported_at",
    "reported_status",
    "step",
    "progress_pct",
    "error_code",
    "received_at",
    "run_key",
)

# Fields added by the platform (not part of the station's content).
PLATFORM_FIELDS = ("received_at", "run_key")

# IDs: letters, digits and dashes only. "_" is the file-name separator and
# "#" is the run_key separator, so neither may appear inside an ID.
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,63}$")
MAX_TEXT_LEN = 128
MAX_UPLOAD_BYTES = 64 * 1024
FUTURE_TOLERANCE = timedelta(minutes=5)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def to_utc_iso(dt: datetime) -> str:
    """Format as 2026-11-28T18:02:00Z (UTC, second precision)."""
    return dt.astimezone(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_timestamp(value: str) -> datetime:
    """Accept ISO 8601 ('2026-11-28T18:02:00Z', offsets, fractions) or the
    layout's '2026-11-28 18:02:00'. Timestamps without a zone are UTC."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("must be a non-empty timestamp string")
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)  # raises ValueError on bad input
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def run_key_for(unit_sn: str, run_id: str) -> str:
    return f"{unit_sn}#{run_id}"


def expected_filename(unit_sn: str, run_id: str, event_id: str) -> str:
    return f"{unit_sn}_{run_id}_{event_id}.json"


def order_event(event: dict) -> dict:
    ordered = {k: event[k] for k in EVENT_KEY_ORDER if k in event}
    ordered.update({k: v for k, v in event.items() if k not in ordered})
    return ordered


def station_content(event: dict) -> dict:
    """The part of an event that came from the station (used to tell an
    identical retry from a conflicting upload)."""
    return {k: _plain(v) for k, v in event.items() if k not in PLATFORM_FIELDS}


def _plain(value: Any) -> Any:
    """DynamoDB returns numbers as Decimal; compare/serialize them as int/float."""
    try:
        from decimal import Decimal
    except ImportError:  # pragma: no cover
        return value
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    return value


def plain_event(event: dict) -> dict:
    return order_event({k: _plain(v) for k, v in event.items()})


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate_payload(payload: Any, received_at: datetime) -> tuple[Optional[dict], list[str]]:
    """Return (normalized_event_without_platform_fields, errors)."""
    if not isinstance(payload, dict):
        return None, ["top-level JSON value must be an object"]

    data = dict(payload)
    errors: list[str] = []

    # Accept the layout's "unit_id" as an alias for "unit_sn".
    if "unit_sn" not in data and "unit_id" in data:
        data["unit_sn"] = data["unit_id"]
    if "unit_sn" in data and "unit_id" in data and data["unit_sn"] != data["unit_id"]:
        errors.append("unit_sn and unit_id are both present but differ")

    unknown = sorted(set(data) - ALLOWED_FIELDS)
    if unknown:
        errors.append(f"unknown field(s): {', '.join(unknown)}")

    for name in REQUIRED_FIELDS:
        if name not in data or data[name] is None:
            errors.append(f"missing required field: {name}")

    for name in ("event_id", "run_id", "unit_sn", "unit_id"):
        if name in data and data[name] is not None:
            v = data[name]
            if not isinstance(v, str) or not ID_RE.match(v):
                errors.append(f"{name} must be 1-64 letters, digits or dashes (got {v!r})")

    status = data.get("reported_status")
    if status is not None and status not in ALLOWED_STATUSES:
        errors.append(f"reported_status must be one of {list(ALLOWED_STATUSES)} (got {status!r})")

    step = data.get("step")
    if step is not None and (not isinstance(step, str) or not step.strip() or len(step) > MAX_TEXT_LEN):
        errors.append("step must be a non-empty string")

    reported_at_iso = None
    if data.get("reported_at") is not None:
        try:
            reported_dt = parse_timestamp(data["reported_at"])
            if reported_dt > received_at + FUTURE_TOLERANCE:
                errors.append("reported_at is more than 5 minutes after the upload was received")
            reported_at_iso = to_utc_iso(reported_dt)
        except (ValueError, TypeError):
            errors.append(f"reported_at is not a valid timestamp (got {data['reported_at']!r})")

    progress = data.get("progress_pct")
    if progress is not None:
        if isinstance(progress, bool) or not isinstance(progress, int) or not 0 <= progress <= 100:
            errors.append(f"progress_pct must be an integer from 0 to 100 (got {progress!r})")

    err_code = data.get("error_code")
    if err_code is not None and (not isinstance(err_code, str) or not ID_RE.match(err_code.replace("_", "-"))):
        errors.append(f"error_code must be null or a short code like MEM_TIMEOUT (got {err_code!r})")

    env = data.get("environment")
    if env is not None and (not isinstance(env, str) or not env.strip() or len(env) > MAX_TEXT_LEN):
        errors.append("environment must be a non-empty string")

    if errors:
        return None, errors

    event = {
        "event_id": data["event_id"],
        "run_id": data["run_id"],
        "unit_sn": data["unit_sn"],
        "environment": data.get("environment"),
        "reported_at": reported_at_iso,
        "reported_status": status,
        "step": step.strip(),
        "progress_pct": progress,
        "error_code": err_code,
    }
    if "unit_id" in data:
        event["unit_id"] = data["unit_id"]  # preserve the input field
    return order_event(event), []


# ---------------------------------------------------------------------------
# Processing
# ---------------------------------------------------------------------------

class EventStore(Protocol):
    def put_if_absent(self, item: dict) -> Optional[dict]:
        """Insert item keyed by (run_key, event_id). Return None if inserted,
        otherwise the item that already exists."""


@dataclass
class Outcome:
    upload: str
    outcome: str  # accepted | duplicate | conflict | rejected
    reason: Optional[str] = None
    details: list[str] = field(default_factory=list)
    event: Optional[dict] = None
    existing_event: Optional[dict] = None

    def to_dict(self) -> dict:
        d = {"upload": self.upload, "outcome": self.outcome}
        if self.reason:
            d["reason"] = self.reason
        if self.details:
            d["details"] = self.details
        if self.event is not None:
            d["event"] = plain_event(self.event)
        if self.existing_event is not None:
            d["existing_event"] = plain_event(self.existing_event)
        return d


def process_upload(upload_key: str, raw: bytes, received_at: datetime, store: EventStore) -> Outcome:
    """Process one uploaded status file. Never raises for bad input; storage
    errors (e.g. AWS throttling) propagate so the caller can retry."""
    received_at = received_at.astimezone(timezone.utc).replace(microsecond=0)

    if len(raw) > MAX_UPLOAD_BYTES:
        return Outcome(upload_key, "rejected", "too_large", [f"{len(raw)} bytes > {MAX_UPLOAD_BYTES}"])

    try:
        payload = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return Outcome(upload_key, "rejected", "malformed_json", [str(exc)])

    event, errors = validate_payload(payload, received_at)
    if errors:
        return Outcome(upload_key, "rejected", "validation_failed", errors)

    filename = upload_key.rsplit("/", 1)[-1]
    expected = expected_filename(event["unit_sn"], event["run_id"], event["event_id"])
    if filename != expected:
        return Outcome(
            upload_key, "rejected", "filename_mismatch",
            [f"file name must be <unit_sn>_<run_id>_<event_id>.json: expected {expected}, got {filename}"],
        )

    item = dict(event)
    item["received_at"] = to_utc_iso(received_at)
    item["run_key"] = run_key_for(event["unit_sn"], event["run_id"])
    item = order_event(item)

    existing = store.put_if_absent(item)
    if existing is None:
        return Outcome(upload_key, "accepted", event=item)

    if station_content(existing) == station_content(item):
        # Identical retry: keep the original received_at, write nothing.
        return Outcome(upload_key, "duplicate", "identical_retry", event=existing)

    diff = sorted(
        k for k in set(station_content(existing)) | set(station_content(item))
        if station_content(existing).get(k) != station_content(item).get(k)
    )
    return Outcome(
        upload_key, "conflict", "conflicting_content_for_event_id",
        [f"same unit/run/event ID with different content in: {', '.join(diff)}"],
        event=item, existing_event=existing,
    )


# ---------------------------------------------------------------------------
# Local store (used by local runner and tests)
# ---------------------------------------------------------------------------

class InMemoryStore:
    def __init__(self, items: Optional[list[dict]] = None):
        self.items: dict[tuple[str, str], dict] = {}
        for it in items or []:
            self.items[(it["run_key"], it["event_id"])] = it

    def put_if_absent(self, item: dict) -> Optional[dict]:
        key = (item["run_key"], item["event_id"])
        if key in self.items:
            return self.items[key]
        self.items[key] = dict(item)
        return None

    def all_events(self) -> list[dict]:
        return sorted(
            self.items.values(),
            key=lambda e: (e["unit_sn"], e["run_id"], e["reported_at"], e["event_id"]),
        )
