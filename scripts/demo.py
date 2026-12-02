"""Launch TestOps locally and demonstrate the live team pipeline."""

from contextlib import contextmanager, suppress
from datetime import datetime, timedelta, timezone
import json
import os
import signal
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import urlopen
from uuid import uuid4

from boto3.dynamodb.conditions import Key
from botocore.exceptions import BotoCoreError, ClientError

from ingestion.generator.generate_status_files import expected_filename, make_event
from monitoring.rules import DEFAULT_TIMEOUT_SECONDS
from scripts.team import ACCOUNT, PROFILE, REGION, ROOT, team_session

API = "http://127.0.0.1:8000"
DASHBOARD = "http://127.0.0.1:5173/"


def wait_for(check, description, timeout=90):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = check()
        if result:
            return result
        time.sleep(3)
    raise RuntimeError(f"Timed out waiting for {description}.")


def api_json(path):
    with urlopen(API + path, timeout=10) as response:
        return json.load(response)


@contextmanager
def local_servers():
    env = os.environ.copy()
    for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN",
                 "AWS_SECURITY_TOKEN", "AWS_DEFAULT_PROFILE"):
        env.pop(name, None)
    api_env = env | {
        "AWS_PROFILE": PROFILE, "AWS_REGION": REGION, "AWS_DEFAULT_REGION": REGION,
        "AWS_EC2_METADATA_DISABLED": "true", "DATA_SOURCE": "aws",
        "CURRENT_RUNS_TABLE": "current_runs", "ALERTS_TABLE": "alerts", "TEST_EVENTS_TABLE": "test_events",
    }
    commands = (
        ([sys.executable, "-B", "-m", "uvicorn", "--app-dir", "api", "main:app",
          "--host", "127.0.0.1", "--port", "8000", "--no-access-log"], api_env, API + "/openapi.json"),
        (["npm", "--prefix", "dashboard", "run", "dev", "--", "--port", "5173", "--strictPort"],
         env | {"VITE_API_BASE_URL": API}, DASHBOARD),
    )
    processes = []
    try:
        for command, child_env, url in commands:
            process = subprocess.Popen(command, cwd=ROOT, env=child_env, start_new_session=True)
            processes.append(process)

            def ready():
                if process.poll() is not None:
                    raise RuntimeError(f"{command[0]} exited with code {process.returncode} during startup.")
                try:
                    with urlopen(url, timeout=2) as response:
                        return response.status == 200
                except (URLError, TimeoutError):
                    return False

            wait_for(ready, url, timeout=30)

        for route in ("/runs", "/alerts", "/metrics"):
            api_json(route)
        print(f"Dashboard {DASHBOARD}   API docs {API}/docs", flush=True)
        print("Keep this terminal open. Ctrl+C stops the local API and dashboard.", flush=True)
        yield
    finally:
        for process in reversed(processes):
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGTERM)
        for process in processes:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                with suppress(ProcessLookupError):
                    os.killpg(process.pid, signal.SIGKILL)
                process.wait()


class LiveDemo:
    def __init__(self, session):
        config = json.loads((ROOT / "ingestion" / "aws_config.json").read_text())
        self.bucket = config["bucket"]
        self.prefix = config["upload_prefix"]
        self.s3 = session.client("s3")
        dynamodb = session.resource("dynamodb")
        self.runs = dynamodb.Table("current_runs")
        self.alerts = dynamodb.Table("alerts")

    def send(self, unit, run, number, status, step, progress, error=None):
        event = make_event(unit, run, number, datetime.now(timezone.utc), status, step,
                           progress, error, environment="presentation-demo")
        key = self.prefix + expected_filename(unit, run, event["event_id"])
        self.s3.put_object(
            Bucket=self.bucket, Key=key, Body=json.dumps(event).encode(),
            ContentType="application/json", ExpectedBucketOwner=ACCOUNT, IfNoneMatch="*",
        )
        return self.wait_run(unit, run, status, event["event_id"])

    def wait_run(self, unit, run, status, event_id, timeout=90):
        def matches(item):
            return item.get("state") == status and item.get("last_event_id") == event_id

        def check():
            item = self.runs.get_item(Key={"unit_id": unit, "run_id": run}, ConsistentRead=True).get("Item", {})
            if not matches(item):
                return None
            if not any(row["unit_id"] == unit and row["run_id"] == run and matches(row)
                       for row in api_json("/runs")["runs"]):
                return None
            try:
                history = api_json(f"/runs/{quote(run)}/history")["events"]
            except HTTPError as error:
                if error.code == 404:
                    return None
                raise
            if any(row.get("unit_sn") == unit and row["event_id"] == event_id for row in history):
                return item
            return None

        item = wait_for(check, f"{unit} {run} to reach {status} in current_runs and /runs", timeout)
        print(f"{unit} {run} is {status} in DynamoDB and the API ({event_id}).", flush=True)
        return item

    def wait_alert(self, unit, run, reason, resolved=False):
        def check():
            items = self.alerts.query(
                IndexName="run_index", KeyConditionExpression=Key("run_key").eq(f"{unit}#{run}"),
            )["Items"]
            matching = [item for item in items if item["reason"] == reason]
            if len(matching) > 1:
                raise RuntimeError(f"Expected one {reason} alert for {unit} {run}.")
            if matching and bool(matching[0]["resolved_at"]) == resolved:
                alert = matching[0]
                if any(item["alert_id"] == alert["alert_id"] and item["opened_at"] == alert["opened_at"]
                       and item["resolved_at"] == alert["resolved_at"]
                       for item in api_json("/alerts")["alerts"]):
                    return alert
            return None

        alert = wait_for(check, f"{reason} alert in run_index and /alerts")
        print(f"{reason} {'resolved' if resolved else 'active'} on {run}: {alert['alert_id']}", flush=True)
        return alert

    def quick(self, unit, run):
        self.send(unit, run, 1, "running", "second test stage", 33)
        input("Show the running row, then press Enter to report a failure. ")
        self.send(unit, run, 2, "failed", "second test stage", 33, "MEM_TIMEOUT")
        self.wait_alert(unit, run, "test_failed")
        input("Show the failed row and alert, then press Enter to start a retest. ")
        retest = run + "-RETEST"
        self.send(unit, retest, 1, "running", "first test stage", 0)
        self.wait_run(unit, run, "failed", "EVT-002")
        input("Show both attempts, then press Enter to mark the retest passed. ")
        self.send(unit, retest, 2, "passed", "final test stage", 100)

    def stall(self, unit, run):
        running = self.send(unit, run, 1, "running", "second test stage", 33)
        earliest = datetime.fromisoformat(running["last_received_at"]) + timedelta(seconds=DEFAULT_TIMEOUT_SECONDS)
        print("Waiting for the live 600-second timeout and the next one-minute check.", flush=True)
        while (remaining := (earliest - datetime.now(timezone.utc)).total_seconds()) > 0:
            time.sleep(min(remaining, 20))
        self.wait_run(unit, run, "stalled", "EVT-001", timeout=180)
        opened = self.wait_alert(unit, run, "missing_update")
        if datetime.fromisoformat(opened["opened_at"]) < earliest:
            raise RuntimeError("The stall opened before the 600-second threshold.")
        input("Show the stalled row and active alert, then press Enter to resume. ")
        self.send(unit, run, 2, "running", "second test stage resumed", 67)
        resolved = self.wait_alert(unit, run, "missing_update", resolved=True)
        if (resolved["alert_id"], resolved["opened_at"]) != (opened["alert_id"], opened["opened_at"]):
            raise RuntimeError("The recovered alert must retain its ID and opened_at.")
        input("Show the running row and resolved alert, then press Enter to mark the attempt passed. ")
        self.send(unit, run, 3, "passed", "final test stage", 100)


def main():
    demo = LiveDemo(team_session())
    with local_servers():
        while True:
            mode = input("Choose quick, stall, or quit: ").strip().lower()
            if mode == "quit":
                return
            if mode not in {"quick", "stall"}:
                continue
            suffix = uuid4().hex[:12].upper()
            unit, run = f"CT-DEMO-{suffix}", f"RUN-DEMO-{suffix}"
            print(f"Search runs for {unit}. The first attempt is {run}.", flush=True)
            if mode == "quick":
                demo.quick(unit, run)
            else:
                demo.stall(unit, run)


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nLocal demo stopped.")
    except (BotoCoreError, ClientError, OSError, RuntimeError) as error:
        raise SystemExit(str(error)) from None
