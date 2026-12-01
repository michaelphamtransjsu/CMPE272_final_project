"""S3-triggered ingestion Lambda (Person 1).

Trigger: s3:ObjectCreated:* on s3://<bucket>/incoming/*.json
For each uploaded status file:
  * read it, validate it, add received_at (the S3 event time = when the
    platform first received the upload),
  * write one accepted event to the DynamoDB test_events table,
  * treat an identical re-upload as a duplicate (no new write),
  * record rejected uploads under s3://<bucket>/rejected/ and conflicting
    uploads under s3://<bucket>/review/, each with a reason,
  * log one JSON line per upload (upload identifier + outcome) to CloudWatch.

Environment variables:
  TEST_EVENTS_TABLE  (default "test_events")
  REJECTED_PREFIX    (default "rejected/")
  REVIEW_PREFIX      (default "review/")
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import unquote_plus

import boto3
from botocore.exceptions import ClientError

from ingest_core import Outcome, parse_timestamp, plain_event, process_upload, to_utc_iso

LOG = logging.getLogger()
LOG.setLevel(logging.INFO)

TEST_EVENTS_TABLE = os.environ.get("TEST_EVENTS_TABLE", "test_events")
REJECTED_PREFIX = os.environ.get("REJECTED_PREFIX", "rejected/")
REVIEW_PREFIX = os.environ.get("REVIEW_PREFIX", "review/")

_s3 = None
_table = None


def _clients():
    global _s3, _table
    if _s3 is None:
        _s3 = boto3.client("s3")
        _table = boto3.resource("dynamodb").Table(TEST_EVENTS_TABLE)
    return _s3, _table


class DynamoEventStore:
    """test_events table: PK run_key ("<unit_sn>#<run_id>"), SK event_id."""

    def __init__(self, table):
        self.table = table

    def put_if_absent(self, item: dict) -> Optional[dict]:
        try:
            self.table.put_item(
                Item=item,
                ConditionExpression="attribute_not_exists(run_key) AND attribute_not_exists(event_id)",
            )
            return None
        except ClientError as exc:
            if exc.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
        resp = self.table.get_item(
            Key={"run_key": item["run_key"], "event_id": item["event_id"]}, ConsistentRead=True
        )
        return resp.get("Item")


def _record_problem(s3, bucket: str, key: str, outcome: Outcome) -> str:
    prefix = REVIEW_PREFIX if outcome.outcome == "conflict" else REJECTED_PREFIX
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    name = key.rsplit("/", 1)[-1]
    record_key = f"{prefix}{name}.{stamp}.reason.json"
    body = {"bucket": bucket, "recorded_at": to_utc_iso(datetime.now(timezone.utc)), **outcome.to_dict()}
    s3.put_object(
        Bucket=bucket, Key=record_key, ContentType="application/json",
        Body=json.dumps(body, indent=2, default=str).encode(),
    )
    return record_key


def lambda_handler(event, context):
    s3, table = _clients()
    store = DynamoEventStore(table)
    results = []

    for record in event.get("Records", []):
        bucket = record["s3"]["bucket"]["name"]
        key = unquote_plus(record["s3"]["object"]["key"])
        etag = record["s3"]["object"].get("eTag")
        version = record["s3"]["object"].get("versionId")
        try:
            received_at = parse_timestamp(record["eventTime"])
        except (KeyError, ValueError):
            received_at = datetime.now(timezone.utc)

        raw = s3.get_object(Bucket=bucket, Key=key)["Body"].read()
        outcome = process_upload(key, raw, received_at, store)

        log_line = {
            "upload": f"s3://{bucket}/{key}",
            "etag": etag,
            "version_id": version,
            "received_at": to_utc_iso(received_at),
            "outcome": outcome.outcome,
        }
        if outcome.reason:
            log_line["reason"] = outcome.reason
        if outcome.details:
            log_line["details"] = outcome.details
        if outcome.event:
            ev = plain_event(outcome.event)
            log_line["event"] = {k: ev.get(k) for k in ("unit_sn", "run_id", "event_id", "reported_status", "step")}

        if outcome.outcome in ("rejected", "conflict"):
            log_line["record"] = f"s3://{bucket}/{_record_problem(s3, bucket, key, outcome)}"
            LOG.warning(json.dumps(log_line, default=str))
        else:
            LOG.info(json.dumps(log_line, default=str))
        results.append(log_line)

    return {"processed": len(results), "results": results}
