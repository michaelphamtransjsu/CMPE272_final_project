import json
import os
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from monitoring.__main__ import MONITORING_DIR, LocalMonitor, replay
from monitoring.rules import Run, parse_timestamp

try:
    import boto3
    from moto import mock_aws

    from monitoring import aws
except ModuleNotFoundError as error:
    if error.name not in {"boto3", "moto"}:
        raise
    mock_aws = None

TIMEOUT = timedelta(minutes=10)


def utc(time: str) -> datetime:
    return parse_timestamp(f"2026-11-28T{time}Z")


def station_event(**changes) -> dict:
    record = {
        "event_id": "EVT-002",
        "run_id": "RUN-1042",
        "unit_id": "CT-007",
        "environment": "lab-a",
        "reported_at": "2026-11-28T18:02:00Z",
        "reported_status": "running",
        "step": "memory_check",
        "progress_pct": 40,
        "error_code": None,
        "received_at": "2026-11-28T18:02:03Z",
    }
    return record | changes


class MonitoringTests(unittest.TestCase):
    def setUp(self):
        self.monitor = LocalMonitor()
        self.key = ("CT-007", "RUN-1042")

    def test_retries_and_older_reports_leave_state_and_silence_clock_unchanged(self):
        original = station_event()
        retry = original | {"received_at": "2026-11-28T18:11:00Z"}
        older = station_event(
            event_id="EVT-999",
            reported_at="2026-11-28T18:01:00Z",
            received_at="2026-11-28T18:11:01Z",
            reported_status="failed",
            step="older_step",
        )
        for report in (original, retry, older):
            self.monitor.apply(report)

        running = self.monitor.runs[self.key]
        self.assertEqual(running.step, "memory_check")
        self.assertEqual(running.last_received_at, original["received_at"])
        self.monitor.check(utc("18:12:02"), TIMEOUT)
        self.assertEqual(self.monitor.runs[self.key].state, "running")
        self.assertFalse(self.monitor.alerts)

        self.monitor.check(utc("18:12:03"), TIMEOUT)
        self.assertEqual(self.monitor.runs[self.key].state, "stalled")
        opened, = self.monitor.alerts.values()
        self.assertEqual(opened["reason"], "missing_update")
        self.assertEqual(opened["opened_at"], "2026-11-28T18:12:03Z")
        self.assertIsNone(opened["resolved_at"])
        snapshot = opened.copy()

        self.monitor.apply(retry)
        self.monitor.apply(older)
        self.monitor.check(utc("18:25:00"), TIMEOUT)
        self.assertEqual(self.monitor.runs[self.key].state, "stalled")
        self.assertEqual(self.monitor.alerts, {snapshot["alert_id"]: snapshot})

    def test_equal_report_times_use_event_id_as_tie_breaker(self):
        self.monitor.apply(station_event())
        self.monitor.apply(station_event(
            event_id="EVT-003",
            reported_at="2026-11-28T10:02:00-08:00",
            received_at="2026-11-28T18:02:04Z",
            step="network_check",
        ))
        self.monitor.apply(station_event(event_id="EVT-001", reported_status="queued"))
        run = self.monitor.runs[self.key]
        self.assertEqual(run.last_event_id, "EVT-003")
        self.assertEqual(run.step, "network_check")
        self.assertEqual(run.last_received_at, "2026-11-28T18:02:04Z")

    def test_two_units_sharing_a_run_id_have_independent_stalls(self):
        self.monitor.apply(station_event())
        self.monitor.apply(station_event(unit_id="CT-008", event_id="EVT-010"))
        self.monitor.check(utc("18:13:00"), TIMEOUT)
        self.assertEqual(len(self.monitor.runs), 2)
        self.assertEqual(len(self.monitor.alerts), 2)

        self.monitor.apply(station_event(
            unit_id="CT-008",
            event_id="EVT-011",
            reported_status="passed",
            reported_at="2026-11-28T18:14:00Z",
            received_at="2026-11-28T18:14:03Z",
        ))
        self.assertEqual(self.monitor.runs[self.key].state, "stalled")
        self.assertEqual(self.monitor.runs[("CT-008", "RUN-1042")].state, "passed")
        resolved = [alert for alert in self.monitor.alerts.values() if alert["resolved_at"]]
        self.assertEqual(len(resolved), 1)

    def test_failed_attempt_and_passed_retest_remain_in_history(self):
        failure = station_event(reported_status="failed", error_code="MEMORY_CHECK_FAILED")
        retest = station_event(run_id="RUN-1043", event_id="EVT-003")
        passed = station_event(
            run_id="RUN-1043", event_id="EVT-004", reported_status="passed",
            reported_at="2026-11-28T18:04:00Z", received_at="2026-11-28T18:04:03Z",
            step="final_verify",
        )
        later = station_event(
            event_id="EVT-005", reported_at="2026-11-28T18:05:00Z",
            received_at="2026-11-28T18:05:03Z",
        )
        for report in (failure, failure, retest, passed, later):
            self.monitor.apply(report)

        self.monitor.check(utc("19:00:00"), TIMEOUT)
        self.assertEqual(self.monitor.runs[self.key].state, "failed")
        self.assertEqual(self.monitor.runs[("CT-007", "RUN-1043")].state, "passed")
        alert, = self.monitor.alerts.values()
        self.assertEqual(alert["run_id"], "RUN-1042")
        self.assertEqual(alert["reason"], "test_failed")
        self.assertEqual(alert["opened_at"], failure["received_at"])
        self.assertIsNone(alert["resolved_at"])
        self.assertEqual(alert["step"], failure["step"])
        self.assertEqual(alert["error_code"], failure["error_code"])

    def test_fresh_report_resolves_original_alert_and_next_stall_gets_new_id(self):
        short_timeout = timedelta(seconds=30)
        self.monitor.apply(station_event())
        self.monitor.check(utc("18:02:33"), short_timeout)
        first_id, = self.monitor.alerts

        fresh = station_event(
            event_id="EVT-003", step="retry_memory_check",
            reported_at="2026-11-28T18:03:00Z", received_at="2026-11-28T18:03:03Z",
        )
        self.monitor.apply(fresh)
        self.monitor.apply(fresh)
        self.assertEqual(self.monitor.runs[self.key].state, "running")
        self.assertEqual(self.monitor.runs[self.key].step, fresh["step"])
        self.assertEqual(self.monitor.alerts[first_id]["resolved_at"], fresh["received_at"])
        self.assertEqual(len(self.monitor.alerts), 1)

        self.monitor.check(utc("18:03:33"), short_timeout)
        self.monitor.apply(station_event())
        self.monitor.check(utc("18:04:00"), short_timeout)
        self.assertEqual(self.monitor.runs[self.key].state, "stalled")
        second_id, = self.monitor.alerts.keys() - {first_id}
        self.assertEqual(self.monitor.alerts[second_id]["opened_at"], "2026-11-28T18:03:33Z")
        self.assertIsNone(self.monitor.alerts[second_id]["resolved_at"])
        self.assertEqual(self.monitor.alerts[first_id]["opened_at"], "2026-11-28T18:02:33Z")

    def test_queued_runs_are_ineligible_for_stall(self):
        self.monitor.apply(station_event(reported_status="queued", step="waiting"))
        self.monitor.check(utc("20:00:00"), TIMEOUT)
        self.assertEqual(self.monitor.runs[self.key].state, "queued")
        self.assertFalse(self.monitor.alerts)

    def test_unit_sn_is_an_input_alias(self):
        report = station_event(unit_sn="CT-007", run_key="CT-007#RUN-1042")
        del report["unit_id"]
        self.monitor.apply(report)
        current = self.monitor.runs[self.key].public_record()
        self.assertEqual(current["unit_id"], "CT-007")
        self.assertNotIn("unit_sn", current)
        with self.assertRaises(ValueError):
            self.monitor.apply(station_event(unit_sn="CT-999"))

    def test_replay_ignores_ct_099(self):
        self.monitor.apply(station_event(unit_id="CT-099", reported_status="failed"))
        self.assertFalse(self.monitor.runs)
        self.assertFalse(self.monitor.alerts)

    def test_demo_writes_both_snapshots_with_documented_fields(self):
        fixture = MONITORING_DIR / "input/demo_events.json"
        with TemporaryDirectory() as temp:
            output = Path(temp)
            replay(fixture, output, TIMEOUT)
            during = output / "during_stall"
            for directory, expected in ((during, "stalled"), (output, "running")):
                runs = json.loads((directory / "current_runs.json").read_text())["runs"]
                alerts = json.loads((directory / "alerts.json").read_text())["alerts"]
                self.assertEqual([run["state"] for run in runs], ["failed", "passed", expected])
                run_fields = {
                    "unit_id", "run_id", "state", "step",
                    "last_reported_at", "last_received_at", "last_event_id",
                }
                self.assertTrue(all(set(run) == run_fields for run in runs))
                self.assertEqual(len(alerts), 2)
                by_reason = {alert["reason"]: alert for alert in alerts}
                missing = by_reason["missing_update"]
                self.assertEqual(set(missing), {
                    "alert_id", "run_id", "reason", "opened_at", "resolved_at",
                })
                failure_fields = set(missing) | {"step", "error_code"}
                self.assertEqual(set(by_reason["test_failed"]), failure_fields)
                self.assertEqual(missing["opened_at"], "2026-11-28T18:15:03Z")
                if directory == during:
                    self.assertIsNone(missing["resolved_at"])
                    stalled_id = missing["alert_id"]
                else:
                    self.assertEqual(missing["alert_id"], stalled_id)
                    self.assertEqual(missing["resolved_at"], "2026-11-28T18:17:03Z")


@unittest.skipIf(mock_aws is None, "install monitoring/requirements-test.txt for AWS adapter tests")
class DynamoMonitoringTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(mock_aws())
        self.enterContext(patch.dict(os.environ, {
            "AWS_DEFAULT_REGION": "us-west-1",
            "CURRENT_RUNS_TABLE": "monitoring_runs_test",
            "ALERTS_TABLE": "monitoring_alerts_test",
            "STALE_TIMEOUT_SECONDS": "600",
        }))
        self.monitor = aws._configured_monitor()
        self.client = self.monitor.client
        self.client.create_table(
            TableName=self.monitor.current_runs_table,
            KeySchema=[
                {"AttributeName": "unit_id", "KeyType": "HASH"},
                {"AttributeName": "run_id", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": name, "AttributeType": "S"} for name in ("unit_id", "run_id")
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        self.client.create_table(
            TableName=self.monitor.alerts_table,
            KeySchema=[{"AttributeName": "alert_id", "KeyType": "HASH"}],
            AttributeDefinitions=[
                {"AttributeName": name, "AttributeType": "S"}
                for name in ("alert_id", "run_key", "opened_at")
            ],
            GlobalSecondaryIndexes=[{
                "IndexName": "run_index",
                "KeySchema": [
                    {"AttributeName": "run_key", "KeyType": "HASH"},
                    {"AttributeName": "opened_at", "KeyType": "RANGE"},
                ],
                "Projection": {"ProjectionType": "ALL"},
            }],
            BillingMode="PAY_PER_REQUEST",
        )

    def alerts(self):
        return [
            aws._decode(item)
            for item in self.client.scan(TableName=self.monitor.alerts_table)["Items"]
        ]

    def indexed_alerts(self, run_key):
        response = self.client.query(
            TableName=self.monitor.alerts_table,
            IndexName="run_index",
            KeyConditionExpression="run_key = :run_key",
            ExpressionAttributeValues={":run_key": {"S": run_key}},
        )
        return [aws._decode(item) for item in response["Items"]]

    def test_stream_checkpoints_failed_record_and_replays_safely(self):
        def insert(sequence, report):
            return {
                "eventName": "INSERT",
                "dynamodb": {"SequenceNumber": sequence, "NewImage": aws._encode(report)},
            }

        failed = station_event(reported_status="failed", error_code="MEMORY_CHECK_FAILED")
        bad = station_event(unit_id="CT-008", event_id="")
        second = station_event(unit_id="CT-008", event_id="EVT-003")
        other = station_event(unit_id="CT-009", event_id="EVT-004")
        with self.assertLogs("monitoring.aws", level="ERROR"):
            result = aws.stream_handler({"Records": [
                insert("1", failed), insert("2", bad), insert("3", other),
            ]}, None)
        self.assertEqual(result, {"batchItemFailures": [{"itemIdentifier": "2"}]})
        self.assertIsNone(self.monitor._read_run("CT-009", "RUN-1042"))
        result = aws.stream_handler({"Records": [
            {"eventName": "REMOVE"}, insert("1", failed), insert("2", second), insert("3", other),
        ]}, None)
        self.assertEqual(result, {"batchItemFailures": []})
        self.assertEqual(self.monitor._read_run("CT-007", "RUN-1042").state, "failed")
        self.assertEqual(self.monitor._read_run("CT-008", "RUN-1042").state, "running")
        self.assertEqual(self.monitor._read_run("CT-009", "RUN-1042").state, "running")
        alert, = self.indexed_alerts("CT-007#RUN-1042")
        self.assertEqual(alert["unit_id"], "CT-007")
        self.assertEqual(alert["error_code"], "MEMORY_CHECK_FAILED")
        self.assertEqual(alert["opened_at"], failed["received_at"])

    def test_ingestion_stream_stall_stays_indexed_after_recovery(self):
        table = self.client.create_table(
            TableName="test_events",
            KeySchema=[
                {"AttributeName": "run_key", "KeyType": "HASH"},
                {"AttributeName": "event_id", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": name, "AttributeType": "S"}
                for name in ("run_key", "event_id", "reported_at")
            ],
            LocalSecondaryIndexes=[{
                "IndexName": "reported_at_index",
                "KeySchema": [
                    {"AttributeName": "run_key", "KeyType": "HASH"},
                    {"AttributeName": "reported_at", "KeyType": "RANGE"},
                ],
                "Projection": {"ProjectionType": "ALL"},
            }],
            StreamSpecification={"StreamEnabled": True, "StreamViewType": "NEW_IMAGE"},
            BillingMode="PAY_PER_REQUEST",
        )
        stream_arn = table["TableDescription"]["LatestStreamArn"]
        streams = boto3.client("dynamodbstreams")
        shard, = streams.describe_stream(StreamArn=stream_arn)["StreamDescription"]["Shards"]
        iterator = streams.get_shard_iterator(
            StreamArn=stream_arn, ShardId=shard["ShardId"], ShardIteratorType="TRIM_HORIZON",
        )["ShardIterator"]
        events = boto3.resource("dynamodb").Table("test_events")

        def deliver(report, shard_iterator):
            events.put_item(Item=report)
            page = streams.get_records(ShardIterator=shard_iterator)
            self.assertEqual(len(page["Records"]), 1)
            self.assertEqual(aws.stream_handler({"Records": page["Records"]}, None), {"batchItemFailures": []})
            return page["NextShardIterator"]

        run_key = "CT-007#RUN-1042"
        report = station_event(unit_sn="CT-007", run_key=run_key)
        del report["unit_id"]
        iterator = deliver(report, iterator)
        self.assertEqual(self.monitor._read_run("CT-007", "RUN-1042").state, "running")

        with patch.object(aws, "datetime") as clock:
            clock.now.return_value = utc("18:12:03")
            self.assertEqual(aws.stale_handler({}, None), {"stalled": 1})
        alert, = self.indexed_alerts(run_key)
        self.assertEqual(alert["reason"], "missing_update")
        self.assertEqual(alert["opened_at"], "2026-11-28T18:12:03Z")
        self.assertIsNone(alert["resolved_at"])

        fresh = dict(report, event_id="EVT-003", reported_at="2026-11-28T18:13:00Z",
                     received_at="2026-11-28T18:13:03Z")
        deliver(fresh, iterator)
        self.assertEqual(self.monitor._read_run("CT-007", "RUN-1042").state, "running")
        self.assertEqual(self.indexed_alerts(run_key), [dict(alert, resolved_at=fresh["received_at"])])

    def test_resolution_indexes_a_stall_written_before_run_key(self):
        self.monitor.apply(station_event())
        self.monitor.check(utc("18:12:03"), TIMEOUT)
        opened, = self.alerts()
        self.client.update_item(
            TableName=self.monitor.alerts_table,
            Key={"alert_id": {"S": opened["alert_id"]}},
            UpdateExpression="REMOVE run_key",
        )
        self.assertEqual(self.indexed_alerts("CT-007#RUN-1042"), [])
        fresh = station_event(event_id="EVT-003", reported_at="2026-11-28T18:13:00Z",
                              received_at="2026-11-28T18:13:03Z")
        self.monitor.apply(fresh)
        self.assertEqual(
            self.indexed_alerts("CT-007#RUN-1042"), [dict(opened, resolved_at=fresh["received_at"])],
        )

    def test_stream_adapter_and_scheduler_ignore_ct_099(self):
        report = station_event(unit_sn="CT-099", run_key="CT-099#RUN-1042")
        del report["unit_id"]
        self.assertFalse(self.monitor.apply(report))
        self.assertIsNone(self.monitor._read_run("CT-099", "RUN-1042"))

        existing = Run(
            unit_id="CT-099", run_id=report["run_id"], state="running", step=report["step"],
            last_reported_at=report["reported_at"], last_received_at=report["received_at"],
            last_event_id=report["event_id"],
        )
        self.client.put_item(TableName=self.monitor.current_runs_table, Item=aws._encode(existing.public_record()))
        with patch.object(aws, "datetime") as clock:
            clock.now.return_value = utc("20:00:00")
            self.assertEqual(aws.stale_handler({}, None), {"stalled": 0})
        self.assertEqual(self.monitor._read_run("CT-099", "RUN-1042"), existing)
        self.assertFalse(self.alerts())

    def test_scheduled_handler_keeps_first_open_time_across_scan_pages(self):
        self.monitor.apply(station_event())
        self.monitor.apply(station_event(unit_id="CT-008", event_id="EVT-003"))
        scan = self.client.scan
        with (
            patch.object(aws, "_configured_monitor", return_value=self.monitor),
            patch.object(aws, "datetime") as clock,
            patch.object(self.client, "scan", side_effect=lambda **kwargs: scan(**kwargs, Limit=1)),
        ):
            clock.now.return_value = utc("18:13:00")
            self.assertEqual(aws.stale_handler({}, None), {"stalled": 2})
            clock.now.return_value = utc("18:14:00")
            self.assertEqual(aws.stale_handler({}, None), {"stalled": 0})
        alerts = self.alerts()
        self.assertEqual(len(alerts), 2)
        self.assertEqual({alert["opened_at"] for alert in alerts}, {"2026-11-28T18:13:00Z"})

    def test_stale_write_loses_race_to_fresh_update(self):
        self.monitor.apply(station_event())
        other = aws._configured_monitor()
        transact = self.client.transact_write_items

        def update_first(**request):
            other.apply(station_event(
                event_id="EVT-003", step="network_check", reported_at="2026-11-28T18:12:30Z",
                received_at="2026-11-28T18:12:33Z",
            ))
            return transact(**request)

        with patch.object(self.client, "transact_write_items", side_effect=update_first):
            self.assertEqual(self.monitor.check(utc("18:13:00"), TIMEOUT), 0)
        run = self.monitor._read_run("CT-007", "RUN-1042")
        self.assertEqual((run.state, run.step), ("running", "network_check"))
        self.assertFalse(self.alerts())

    def test_fresh_failure_resolves_stall_that_won_the_write_race(self):
        self.monitor.apply(station_event())
        other = aws._configured_monitor()
        transact = self.client.transact_write_items

        def stall_first(**request):
            other.check(utc("18:13:00"), TIMEOUT)
            return transact(**request)

        failure = station_event(
            event_id="EVT-003", reported_status="failed", error_code="NETWORK_TIMEOUT",
            step="network_check", reported_at="2026-11-28T18:12:30Z",
            received_at="2026-11-28T18:12:33Z",
        )
        with patch.object(self.client, "transact_write_items", side_effect=stall_first):
            self.assertTrue(self.monitor.apply(failure))
        self.assertFalse(self.monitor.apply(failure))
        run = self.monitor._read_run("CT-007", "RUN-1042")
        self.assertEqual(run.state, "failed")
        alerts = self.alerts()
        self.assertEqual(len(alerts), 2)
        by_reason = {alert["reason"]: alert for alert in alerts}
        self.assertEqual(by_reason["test_failed"]["error_code"], "NETWORK_TIMEOUT")
        missing_alert = by_reason["missing_update"]
        self.assertEqual(missing_alert["opened_at"], "2026-11-28T18:13:00Z")
        self.assertEqual(missing_alert["resolved_at"], missing_alert["opened_at"])


if __name__ == "__main__":
    unittest.main()
