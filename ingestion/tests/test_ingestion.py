"""Tests for Person 1's ingestion component.

Run from the ingestion/ folder:   python -m pytest -q
The AWS tests use moto (fake AWS in memory) - no account or credentials needed.
"""

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lambda_src"))
sys.path.insert(0, str(ROOT / "generator"))
sys.path.insert(0, str(ROOT / "infra"))
sys.path.insert(0, str(ROOT / "local"))

from ingest_core import InMemoryStore, parse_timestamp, process_upload, validate_payload  # noqa: E402

T0 = datetime(2026, 11, 28, 18, 2, 3, tzinfo=timezone.utc)
SAMPLE = {
    "event_id": "EVT-002", "run_id": "RUN-1042", "unit_sn": "CT-007", "environment": "lab-a",
    "reported_at": "2026-11-28T18:02:00Z", "reported_status": "running", "step": "first test stage",
    "progress_pct": 33, "error_code": None,
}
NAME = "incoming/CT-007_RUN-1042_EVT-002.json"


def raw(obj):
    return json.dumps(obj).encode()


# --- validation -------------------------------------------------------------

def test_accepts_sample_and_adds_received_at():
    store = InMemoryStore()
    out = process_upload(NAME, raw(SAMPLE), T0, store)
    assert out.outcome == "accepted"
    assert out.event["received_at"] == "2026-11-28T18:02:03Z"
    assert out.event["run_key"] == "CT-007#RUN-1042"
    for k, v in SAMPLE.items():
        assert out.event[k] == v  # input fields preserved


def test_layout_format_unit_id_and_space_timestamp():
    layout = {"event_id": "EVT-002", "run_id": "RUN-1042", "unit_id": "CT-007",
              "reported_status": "running", "step": "first test stage", "reported_at": "2026-11-28 18:02:00"}
    out = process_upload(NAME, raw(layout), T0, InMemoryStore())
    assert out.outcome == "accepted"
    assert out.event["unit_sn"] == "CT-007" and out.event["unit_id"] == "CT-007"
    assert out.event["reported_at"] == "2026-11-28T18:02:00Z"
    assert out.event["error_code"] is None and out.event["progress_pct"] is None


@pytest.mark.parametrize("change, fragment", [
    ({"reported_status": "done"}, "reported_status"),
    ({"progress_pct": 140}, "progress_pct"),
    ({"progress_pct": True}, "progress_pct"),
    ({"reported_at": "yesterday"}, "reported_at"),
    ({"reported_at": "2026-11-28T19:00:00Z"}, "after the upload"),
    ({"run_id": "RUN_1042"}, "run_id"),
    ({"step": ""}, "step"),
    ({"extra": 1}, "unknown field"),
    ({"error_code": 5}, "error_code"),
])
def test_rejects_invalid_fields(change, fragment):
    _, errors = validate_payload({**SAMPLE, **change}, T0)
    assert any(fragment in e for e in errors), errors


@pytest.mark.parametrize("field", ["event_id", "run_id", "unit_sn", "reported_status", "step", "reported_at"])
def test_rejects_missing_required(field):
    payload = {k: v for k, v in SAMPLE.items() if k != field}
    out = process_upload(NAME, raw(payload), T0, InMemoryStore())
    assert out.outcome == "rejected" and out.reason == "validation_failed"


def test_malformed_json_creates_no_event():
    store = InMemoryStore()
    out = process_upload(NAME, b'{"event_id": ', T0, store)
    assert out.outcome == "rejected" and out.reason == "malformed_json"
    assert store.items == {}


def test_non_object_json_rejected():
    assert process_upload(NAME, b"[1,2]", T0, InMemoryStore()).outcome == "rejected"


def test_filename_mismatch_rejected():
    out = process_upload("incoming/CT-007_RUN-1042_EVT-999.json", raw(SAMPLE), T0, InMemoryStore())
    assert out.reason == "filename_mismatch"


# --- duplicates, conflicts, late events --------------------------------------

def test_same_upload_twice_creates_one_event_and_keeps_first_received_at():
    store = InMemoryStore()
    process_upload(NAME, raw(SAMPLE), T0, store)
    out = process_upload(NAME, raw(SAMPLE), T0 + timedelta(minutes=5), store)
    assert out.outcome == "duplicate"
    assert len(store.items) == 1
    assert next(iter(store.items.values()))["received_at"] == "2026-11-28T18:02:03Z"


def test_conflicting_content_is_flagged_and_not_overwritten():
    store = InMemoryStore()
    process_upload(NAME, raw(SAMPLE), T0, store)
    out = process_upload(NAME, raw({**SAMPLE, "reported_status": "failed"}), T0, store)
    assert out.outcome == "conflict"
    assert "reported_status" in out.details[0]
    assert next(iter(store.items.values()))["reported_status"] == "running"


def test_same_event_id_in_different_runs_is_allowed():
    store = InMemoryStore()
    other = {**SAMPLE, "run_id": "RUN-1043"}
    assert process_upload(NAME, raw(SAMPLE), T0, store).outcome == "accepted"
    assert process_upload("incoming/CT-007_RUN-1043_EVT-002.json", raw(other), T0, store).outcome == "accepted"


def test_older_event_with_new_id_is_kept():
    store = InMemoryStore()
    process_upload(NAME, raw(SAMPLE), T0, store)
    older = {**SAMPLE, "event_id": "EVT-001", "reported_status": "queued", "reported_at": "2026-11-28T18:00:00Z"}
    out = process_upload("incoming/CT-007_RUN-1042_EVT-001.json", raw(older), T0 + timedelta(minutes=1), store)
    assert out.outcome == "accepted"
    assert [e["event_id"] for e in store.all_events()] == ["EVT-001", "EVT-002"]


def test_timestamp_parsing():
    assert parse_timestamp("2026-11-28T10:02:00-08:00") == datetime(2026, 11, 28, 18, 2, tzinfo=timezone.utc)


# --- generator --------------------------------------------------------------

def test_generator_files_are_valid_and_follow_stage_rules(tmp_path):
    import generate_status_files as gen
    gen.main(["batch", "--units", "6", "--runs-per-unit", "3", "--out", str(tmp_path), "--seed", "1"])
    files = [p for p in tmp_path.glob("*.json") if p.name != "manifest.json"]
    assert files
    store = InMemoryStore()
    for p in files:
        ev = json.loads(p.read_text())
        out = process_upload(f"incoming/{p.name}", p.read_bytes(),
                             parse_timestamp(ev["reported_at"]) + timedelta(seconds=3), store)
        assert out.outcome == "accepted", (p.name, out.details)

    runs = {}
    for e in store.all_events():
        runs.setdefault(e["run_key"], []).append(e)
    steps = ["first test stage", "second test stage", "final test stage"]
    for evs in runs.values():
        evs.sort(key=lambda e: e["event_id"])
        assert evs[0]["reported_status"] == "queued"
        running_steps = [e["step"] for e in evs if e["reported_status"] == "running"]
        assert running_steps == steps[: len(running_steps)]  # never skips a stage
        terminal = [e for e in evs if e["reported_status"] in ("passed", "failed")]
        assert len(terminal) <= 1 and (not terminal or terminal[0] is evs[-1])
        if terminal and terminal[0]["reported_status"] == "failed":
            assert terminal[0]["error_code"]
        if terminal and terminal[0]["reported_status"] == "passed":
            assert running_steps == steps


def test_generator_is_deterministic(tmp_path):
    import generate_status_files as gen
    a, b = tmp_path / "a", tmp_path / "b"
    gen.main(["batch", "--out", str(a)])
    gen.main(["batch", "--out", str(b)])
    names = sorted(p.name for p in a.glob("*.json") if p.name != "manifest.json")
    assert names == sorted(p.name for p in b.glob("*.json") if p.name != "manifest.json")
    assert all((a / n).read_text() == (b / n).read_text() for n in names)


def test_local_verification_passes():
    import verify_scenarios
    assert verify_scenarios.run_local()


# --- AWS (moto) end-to-end ---------------------------------------------------

@pytest.fixture
def aws(monkeypatch):
    moto = pytest.importorskip("moto")
    for k, v in {"AWS_ACCESS_KEY_ID": "testing", "AWS_SECRET_ACCESS_KEY": "testing",
                 "AWS_DEFAULT_REGION": "us-east-1"}.items():
        monkeypatch.setenv(k, v)
    with moto.mock_aws():
        yield


def s3_event(bucket, key, when="2026-11-28T18:02:03.512Z"):
    return {"Records": [{"eventTime": when, "s3": {"bucket": {"name": bucket},
                                                   "object": {"key": key, "eTag": "abc"}}}]}


def test_setup_creates_bucket_tables_and_lambda_handler_end_to_end(aws):
    import boto3
    import aws_setup

    s3 = boto3.client("s3")
    ddb = boto3.client("dynamodb")
    aws_setup.ensure_bucket(s3, "test-bucket", "us-east-1")
    aws_setup.ensure_tables(ddb)
    aws_setup.ensure_tables(ddb)  # idempotent
    assert sorted(ddb.list_tables()["TableNames"]) == ["alerts", "current_runs", "test_events"]
    assert ddb.describe_table(TableName="test_events")["Table"]["StreamSpecification"]["StreamEnabled"]

    import importlib
    import lambda_function
    importlib.reload(lambda_function)

    s3.put_object(Bucket="test-bucket", Key=NAME, Body=raw(SAMPLE))
    r1 = lambda_function.lambda_handler(s3_event("test-bucket", NAME), None)
    r2 = lambda_function.lambda_handler(s3_event("test-bucket", NAME, "2026-11-28T18:09:00Z"), None)
    assert r1["results"][0]["outcome"] == "accepted"
    assert r2["results"][0]["outcome"] == "duplicate"

    table = boto3.resource("dynamodb").Table("test_events")
    items = table.scan()["Items"]
    assert len(items) == 1 and items[0]["received_at"] == "2026-11-28T18:02:03Z"
    assert items[0]["error_code"] is None and int(items[0]["progress_pct"]) == 33

    bad_key = "incoming/CT-007_RUN-1042_EVT-003.json"
    s3.put_object(Bucket="test-bucket", Key=bad_key, Body=b"{not json")
    r3 = lambda_function.lambda_handler(s3_event("test-bucket", bad_key), None)
    assert r3["results"][0]["outcome"] == "rejected"
    rejected = s3.list_objects_v2(Bucket="test-bucket", Prefix="rejected/CT-")["Contents"]
    record = json.loads(s3.get_object(Bucket="test-bucket", Key=rejected[0]["Key"])["Body"].read())
    assert record["reason"] == "malformed_json"
    assert len(table.scan()["Items"]) == 1

    s3.put_object(Bucket="test-bucket", Key=NAME, Body=raw({**SAMPLE, "step": "second test stage"}))
    r4 = lambda_function.lambda_handler(s3_event("test-bucket", NAME), None)
    assert r4["results"][0]["outcome"] == "conflict"
    assert s3.list_objects_v2(Bucket="test-bucket", Prefix="review/CT-")["KeyCount"] == 1
    assert table.scan()["Items"][0]["step"] == "first test stage"


def test_url_encoded_key(aws):
    import boto3
    import aws_setup
    import importlib
    import lambda_function

    s3 = boto3.client("s3")
    aws_setup.ensure_bucket(s3, "bucket-two", "us-east-1")
    aws_setup.ensure_tables(boto3.client("dynamodb"))
    importlib.reload(lambda_function)
    s3.put_object(Bucket="bucket-two", Key=NAME, Body=raw(SAMPLE))
    out = lambda_function.lambda_handler(s3_event("bucket-two", NAME.replace("/", "%2F")), None)
    assert out["results"][0]["outcome"] == "accepted"
