"""Deploy monitoring into the existing team AWS environment."""

from base64 import b64encode
from hashlib import sha256
from io import BytesIO
import time
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile, ZipInfo

from botocore.exceptions import BotoCoreError, ClientError

from scripts.team import ACCOUNT, REGION, ROOT, team_session

PREFIX = "cmpe272-monitoring"
SCHEDULE_GROUP = "default"
SCHEDULE_NAME = PREFIX + "-stale"
ROLE_PREFIX = f"arn:aws:iam::{ACCOUNT}:role/{PREFIX}"
BATCH_RESPONSE = "ReportBatchItemFailures"


def existing(operation, **kwargs):
    try:
        return operation(**kwargs)
    except ClientError as error:
        if error.response["Error"]["Code"] != "ResourceNotFoundException":
            raise
        return None


def monitoring_package():
    names = [f"monitoring/{name}" for name in ("__init__.py", "rules.py", "aws.py")]
    sources = {name: (ROOT / name).read_bytes() for name in names}
    saved = ROOT / "monitoring" / "monitoring-lambda.zip"
    try:
        packaged = saved.read_bytes()
        with ZipFile(BytesIO(packaged)) as archive:
            if archive.namelist() == names and all(archive.read(n) == sources[n] for n in names):
                return packaged
    except (FileNotFoundError, BadZipFile):
        pass

    output = BytesIO()
    with ZipFile(output, "w") as archive:
        for name, source in sources.items():
            entry = ZipInfo(name)
            entry.compress_type = ZIP_DEFLATED
            archive.writestr(entry, source)
    return output.getvalue()


def key_names(schema):
    return tuple(item["AttributeName"] for item in schema)


def verify_ingestion(session, lambda_client):
    ingestion = lambda_client.get_function_configuration(FunctionName="cmpe272-ingestion")
    if ingestion["State"] != "Active":
        raise RuntimeError(f"cmpe272-ingestion is {ingestion['State']}. Ask Person 1 to check it.")

    dynamodb = session.client("dynamodb")
    tables = {}
    for name, keys in (("test_events", ("run_key", "event_id")),
                       ("current_runs", ("unit_id", "run_id")),
                       ("alerts", ("alert_id",))):
        table = dynamodb.describe_table(TableName=name)["Table"]
        if table["TableStatus"] != "ACTIVE" or key_names(table["KeySchema"]) != keys:
            raise RuntimeError(f"{name} must be active with keys {keys}. Check the team schema.")
        tables[name] = table
    stream = tables["test_events"]
    specification = stream.get("StreamSpecification", {})
    if not specification.get("StreamEnabled") or specification.get("StreamViewType") not in {
        "NEW_IMAGE", "NEW_AND_OLD_IMAGES",
    }:
        raise RuntimeError("test_events needs a stream that includes NewImage.")
    indexes = tables["alerts"].get("GlobalSecondaryIndexes", [])
    if not any(index["IndexName"] == "run_index" and index["IndexStatus"] == "ACTIVE"
               and key_names(index["KeySchema"]) == ("run_key", "opened_at") for index in indexes):
        raise RuntimeError("alerts needs an active run_index on (run_key, opened_at).")
    print("Reusing cmpe272-ingestion and the three shared DynamoDB tables.", flush=True)
    return stream["LatestStreamArn"]


def deploy_function(client, kind, package):
    name = f"{PREFIX}-{kind}"
    role = f"{ROLE_PREFIX}-{kind}-role"
    variables = {"CURRENT_RUNS_TABLE": "current_runs", "ALERTS_TABLE": "alerts"}
    if kind == "stale":
        variables["STALE_TIMEOUT_SECONDS"] = "600"
    settings = {"Runtime": "python3.12", "Handler": f"monitoring.aws.{kind}_handler", "Timeout": 30}
    current = existing(client.get_function_configuration, FunctionName=name)
    if current is None:
        client.create_function(FunctionName=name, Role=role, Code={"ZipFile": package},
                               Environment={"Variables": variables}, **settings)
        client.get_waiter("function_active_v2").wait(FunctionName=name)
        action = "Created"
    else:
        if current["Role"] != role:
            raise RuntimeError(f"{name} uses {current['Role']}. Expected approved role {role}.")
        if current["State"] == "Pending":
            client.get_waiter("function_active_v2").wait(FunctionName=name)
            current = client.get_function_configuration(FunctionName=name)
        if current.get("LastUpdateStatus") == "InProgress":
            client.get_waiter("function_updated_v2").wait(FunctionName=name)
            current = client.get_function_configuration(FunctionName=name)
        if current["State"] != "Active":
            raise RuntimeError(f"{name} is {current['State']}: {current.get('StateReason', '')}")
        action = "Reused"
        current_vars = current.get("Environment", {}).get("Variables", {})
        if any(current[key] != value for key, value in settings.items()) or any(
            current_vars.get(key) != value for key, value in variables.items()
        ):
            client.update_function_configuration(
                FunctionName=name, RevisionId=current["RevisionId"],
                Environment={"Variables": current_vars | variables}, **settings,
            )
            client.get_waiter("function_updated_v2").wait(FunctionName=name)
            current = client.get_function_configuration(FunctionName=name)
            action = "Updated"
        if current["CodeSha256"] != b64encode(sha256(package).digest()).decode():
            client.update_function_code(FunctionName=name, RevisionId=current["RevisionId"], ZipFile=package)
            client.get_waiter("function_updated_v2").wait(FunctionName=name)
            action = "Updated"

    current = client.get_function_configuration(FunctionName=name)
    print(f"{action} {name} ({current['State']}).", flush=True)
    return current["FunctionArn"]


def settled_mapping(client, uuid):
    for _ in range(60):
        current = client.get_event_source_mapping(UUID=uuid)
        if current["State"] in {"Enabled", "Disabled"}:
            return current
        time.sleep(3)
    raise RuntimeError(f"Stream mapping {uuid} is {current['State']}: {current.get('StateTransitionReason', '')}")


def deploy_stream(client, function_arn, stream_arn):
    pages = client.get_paginator("list_event_source_mappings").paginate(FunctionName=function_arn)
    mappings = [mapping for page in pages for mapping in page["EventSourceMappings"]]
    if len(mappings) > 1 or (mappings and mappings[0]["EventSourceArn"] != stream_arn):
        raise RuntimeError(f"Unexpected stream mapping on {function_arn}. Check the existing trigger.")
    current = (settled_mapping(client, mappings[0]["UUID"]) if mappings else
               client.create_event_source_mapping(
                   FunctionName=function_arn, EventSourceArn=stream_arn, StartingPosition="LATEST",
                   Enabled=True, FunctionResponseTypes=[BATCH_RESPONSE],
               ))
    if mappings and (current["State"] != "Enabled" or BATCH_RESPONSE not in current.get("FunctionResponseTypes", [])):
        client.update_event_source_mapping(UUID=current["UUID"], Enabled=True, FunctionResponseTypes=[BATCH_RESPONSE])
    current = settled_mapping(client, current["UUID"])
    if current["State"] != "Enabled" or BATCH_RESPONSE not in current.get("FunctionResponseTypes", []):
        raise RuntimeError(f"Stream mapping {current['UUID']} is missing enabled partial batch responses.")
    print(f"Stream mapping {current['UUID']} enabled with {BATCH_RESPONSE}.", flush=True)


def deploy_schedule(client, function_arn):
    name = {"Name": SCHEDULE_NAME, "GroupName": SCHEDULE_GROUP}
    target = {"Arn": function_arn, "RoleArn": ROLE_PREFIX + "-scheduler-role", "Input": "{}"}
    settings = {"ScheduleExpression": "rate(1 minute)", "State": "ENABLED",
                "FlexibleTimeWindow": {"Mode": "OFF"}}
    current = existing(client.get_schedule, **name)
    if current is None:
        client.create_schedule(Target=target, **name, **settings)
    else:
        if any(current["Target"].get(key) != target[key] for key in ("Arn", "RoleArn")):
            raise RuntimeError(f"Schedule {current['Arn']} has an unexpected target or role.")
        if any(current[key] != value for key, value in settings.items()):
            client.update_schedule(Target=current["Target"], **name, **settings)
    current = client.get_schedule(**name)
    print(f"Schedule {current['Arn']} {current['State']} at {current['ScheduleExpression']}.", flush=True)


def main():
    session = team_session()
    lambda_client = session.client("lambda")
    stream_arn = verify_ingestion(session, lambda_client)
    package = monitoring_package()
    stream_function = deploy_function(lambda_client, "stream", package)
    stale_function = deploy_function(lambda_client, "stale", package)
    deploy_stream(lambda_client, stream_function, stream_arn)
    deploy_schedule(session.client("scheduler"), stale_function)
    print(f"Team backend verified in {REGION}. Start the API and dashboard with the demo command.", flush=True)


if __name__ == "__main__":
    try:
        main()
    except (BotoCoreError, ClientError, OSError, RuntimeError) as error:
        raise SystemExit(str(error)) from None
