"""DynamoDB Streams and EventBridge Scheduler entry points."""

import logging
import os
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

import boto3
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer

from .rules import (
    DEFAULT_TIMEOUT_SECONDS,
    IGNORED_UNIT_ID,
    AcceptedEvent,
    Change,
    Run,
    apply_event,
    check_stale,
    run_key_for,
    timeout_from_seconds,
)

LOGGER = logging.getLogger(__name__)
MAX_WRITE_ATTEMPTS = 4
SERIALIZER = TypeSerializer()
DESERIALIZER = TypeDeserializer()


def _encode(record: dict) -> dict:
    return {key: SERIALIZER.serialize(value) for key, value in record.items()}


def _decode(item: dict) -> dict:
    return {key: DESERIALIZER.deserialize(value) for key, value in item.items()}


class DynamoMonitor:
    def __init__(self, client, current_runs_table: str, alerts_table: str) -> None:
        self.client = client
        self.current_runs_table = current_runs_table
        self.alerts_table = alerts_table

    def apply(self, record: dict) -> bool:
        event = AcceptedEvent.from_record(record)
        if event is None:
            return False
        current = self._read_run(event.unit_id, event.run_id)
        return self._update(current, lambda run: apply_event(run, event))

    def check(self, now: datetime, timeout: timedelta) -> int:
        def decide(run: Run | None) -> Change | None:
            return check_stale(run, now, timeout)

        pages = self.client.get_paginator("scan").paginate(
            TableName=self.current_runs_table,
            ConsistentRead=True,
            FilterExpression="#state = :running AND unit_id <> :ignored",
            ExpressionAttributeNames={"#state": "state"},
            ExpressionAttributeValues=_encode({":running": "running", ":ignored": IGNORED_UNIT_ID}),
        )
        stalled = 0
        for page in pages:
            for item in page["Items"]:
                if self._update(Run(**_decode(item)), decide):
                    stalled += 1
        return stalled

    def _read_run(self, unit_id: str, run_id: str) -> Run | None:
        response = self.client.get_item(
            TableName=self.current_runs_table,
            Key=_encode({"unit_id": unit_id, "run_id": run_id}),
            ConsistentRead=True,
        )
        item = response.get("Item")
        return Run(**_decode(item)) if item is not None else None

    def _update(
        self, current: Run | None, decide: Callable[[Run | None], Change | None]
    ) -> bool:
        for attempt in range(MAX_WRITE_ATTEMPTS):
            change = decide(current)
            if change is None:
                return False
            try:
                self._commit(current, change)
                return True
            except self.client.exceptions.TransactionCanceledException as error:
                reasons = error.response.get("CancellationReasons") or []
                contention = (
                    not reasons
                    or reasons[0].get("Code") == "ConditionalCheckFailed"
                    or any(reason.get("Code") == "TransactionConflict" for reason in reasons)
                )
                if not contention or attempt + 1 == MAX_WRITE_ATTEMPTS:
                    raise
                current = self._read_run(change.run.unit_id, change.run.run_id)

    def _commit(self, previous: Run | None, change: Change) -> None:
        record = change.run.public_record()
        if change.run.stall_opened_at is not None:
            record["stall_opened_at"] = change.run.stall_opened_at
        put_run = {"TableName": self.current_runs_table, "Item": _encode(record)}
        if previous is None:
            put_run["ConditionExpression"] = "attribute_not_exists(unit_id)"
        else:
            # The pair of state and event ID changes on every monitoring transition.
            put_run["ConditionExpression"] = "#state = :state AND last_event_id = :event_id"
            put_run["ExpressionAttributeNames"] = {"#state": "state"}
            put_run["ExpressionAttributeValues"] = _encode(
                {":state": previous.state, ":event_id": previous.last_event_id}
            )
        actions = [{"Put": put_run}]
        run_key = run_key_for(change.run.unit_id, change.run.run_id)

        if change.opened_alert is not None:
            alert = {**change.opened_alert, "unit_id": change.run.unit_id, "run_key": run_key}
            actions.append(
                {
                    "Put": {
                        "TableName": self.alerts_table,
                        "Item": _encode(alert),
                        "ConditionExpression": "attribute_not_exists(alert_id)",
                    }
                }
            )
        if change.resolution is not None:
            resolution = change.resolution
            actions.append(
                {
                    "Update": {
                        "TableName": self.alerts_table,
                        "Key": _encode({"alert_id": resolution.alert_id}),
                        "UpdateExpression": (
                            "SET resolved_at = :resolved_at, "
                            "run_key = if_not_exists(run_key, :run_key)"
                        ),
                        "ConditionExpression": (
                            "attribute_exists(alert_id) AND resolved_at = :unresolved"
                        ),
                        "ExpressionAttributeValues": _encode(
                            {
                                ":resolved_at": resolution.resolved_at,
                                ":unresolved": None,
                                ":run_key": run_key,
                            }
                        ),
                    }
                }
            )

        self.client.transact_write_items(TransactItems=actions)


def _configured_monitor() -> DynamoMonitor:
    return DynamoMonitor(
        boto3.client("dynamodb"),
        os.environ.get("CURRENT_RUNS_TABLE", "current_runs"),
        os.environ.get("ALERTS_TABLE", "alerts"),
    )


def stream_handler(event, context) -> dict:
    monitor = _configured_monitor()
    for record in event["Records"]:
        if record["eventName"] != "INSERT":
            continue
        stream_record = record["dynamodb"]
        try:
            monitor.apply(_decode(stream_record["NewImage"]))
        except Exception:
            sequence_number = stream_record["SequenceNumber"]
            LOGGER.exception("Accepted event processing failed at sequence %s", sequence_number)
            return {"batchItemFailures": [{"itemIdentifier": sequence_number}]}
    return {"batchItemFailures": []}


def stale_handler(event, context) -> dict:
    timeout = timeout_from_seconds(
        os.environ.get("STALE_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT_SECONDS))
    )
    stalled = _configured_monitor().check(datetime.now(timezone.utc), timeout)
    return {"stalled": stalled}
