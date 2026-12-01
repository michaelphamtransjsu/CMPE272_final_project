#!/usr/bin/env python3
"""Create (or tear down) all AWS resources Person 1 owns.

  setup     S3 bucket, 3 DynamoDB tables, ingestion Lambda, S3 -> Lambda trigger
  teardown  delete everything `setup` created
  status    print what exists

Resources
---------
  S3 bucket      cmpe272-test-status-<account>-<region> (or --bucket)
                 incoming/  station uploads (triggers the Lambda)
                 rejected/  reason records for rejected uploads
                 review/    reason records for conflicting uploads
  All tables use provisioned capacity inside DynamoDB's Always Free tier
  (20 of the free 25 read/write units), so table requests cost $0.

  test_events    PK run_key ("<unit_sn>#<run_id>"), SK event_id
                 LSI reported_at_index (run_key, reported_at) for ordered history
                 Stream NEW_IMAGE so Person 2 can react to every accepted event
  current_runs   PK unit_id, SK run_id      (Person 2 writes, Person 3 reads;
                 matches monitoring/aws.py)
  alerts         PK alert_id                (Person 2 writes, Person 3 reads)
                 GSI run_index (run_key, opened_at)
  Lambda         cmpe272-ingestion (python3.12)

IAM: in AWS Academy / Learner Lab you cannot create roles, so the script uses
the existing "LabRole" automatically if it exists. Otherwise it creates a
least-privilege role, or you can pass --role-arn.

Usage
-----
  python infra/aws_setup.py setup --region us-east-1
  python infra/aws_setup.py status
  python infra/aws_setup.py teardown --yes
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import time
import zipfile
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parent.parent
LAMBDA_SRC = ROOT / "lambda_src"
CONFIG_PATH = ROOT / "aws_config.json"

FUNCTION_NAME = "cmpe272-ingestion"
ROLE_NAME = "cmpe272-ingestion-lambda-role"
INCOMING_PREFIX = "incoming/"

# Provisioned capacity sized to stay inside DynamoDB's Always Free tier
# (25 RCU + 25 WCU per account, shared by all tables and GSIs).
# 3 tables + 1 GSI x 5 = 20 RCU / 20 WCU. LSIs share their table's capacity.
CAPACITY = {"ReadCapacityUnits": 5, "WriteCapacityUnits": 5}

TABLES = {
    "test_events": dict(
        AttributeDefinitions=[
            {"AttributeName": "run_key", "AttributeType": "S"},
            {"AttributeName": "event_id", "AttributeType": "S"},
            {"AttributeName": "reported_at", "AttributeType": "S"},
        ],
        KeySchema=[
            {"AttributeName": "run_key", "KeyType": "HASH"},
            {"AttributeName": "event_id", "KeyType": "RANGE"},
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
    ),
    "current_runs": dict(
        AttributeDefinitions=[
            {"AttributeName": "unit_id", "AttributeType": "S"},
            {"AttributeName": "run_id", "AttributeType": "S"},
        ],
        KeySchema=[
            {"AttributeName": "unit_id", "KeyType": "HASH"},
            {"AttributeName": "run_id", "KeyType": "RANGE"},
        ],
    ),
    "alerts": dict(
        AttributeDefinitions=[
            {"AttributeName": "alert_id", "AttributeType": "S"},
            {"AttributeName": "run_key", "AttributeType": "S"},
            {"AttributeName": "opened_at", "AttributeType": "S"},
        ],
        KeySchema=[{"AttributeName": "alert_id", "KeyType": "HASH"}],
        GlobalSecondaryIndexes=[{
            "IndexName": "run_index",
            "KeySchema": [
                {"AttributeName": "run_key", "KeyType": "HASH"},
                {"AttributeName": "opened_at", "KeyType": "RANGE"},
            ],
            "Projection": {"ProjectionType": "ALL"},
            "ProvisionedThroughput": CAPACITY,
        }],
    ),
}


def log(msg):
    print(f"  {msg}")


def code(exc: ClientError) -> str:
    return exc.response["Error"]["Code"]


def lambda_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in ("lambda_function.py", "ingest_core.py"):
            zf.write(LAMBDA_SRC / name, name)
    return buf.getvalue()


# ---------------------------------------------------------------------------

def ensure_bucket(s3, bucket, region):
    try:
        if region == "us-east-1":
            s3.create_bucket(Bucket=bucket)
        else:
            s3.create_bucket(Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": region})
        log(f"created bucket {bucket}")
    except ClientError as e:
        if code(e) not in ("BucketAlreadyOwnedByYou",):
            raise
        log(f"bucket {bucket} already exists")
    s3.put_public_access_block(Bucket=bucket, PublicAccessBlockConfiguration={
        "BlockPublicAcls": True, "IgnorePublicAcls": True, "BlockPublicPolicy": True, "RestrictPublicBuckets": True})
    # Placeholder "folders" so the layout is visible in the console.
    for prefix in (INCOMING_PREFIX, "rejected/", "review/"):
        s3.put_object(Bucket=bucket, Key=prefix, Body=b"")


def fix_key_schema(ddb, name, spec):
    """Recreate a table whose keys changed, but only if it is empty."""
    try:
        table = ddb.describe_table(TableName=name)["Table"]
    except ClientError as e:
        if code(e) == "ResourceNotFoundException":
            return
        raise
    if table["KeySchema"] == spec["KeySchema"]:
        return
    if ddb.scan(TableName=name, Limit=1, ConsistentRead=True).get("Items"):
        sys.exit(f"Table {name} has the wrong keys and contains data. Delete it yourself, then re-run setup.")
    log(f"table {name} has old keys and is empty - recreating it with the new keys ...")
    ddb.delete_table(TableName=name)
    ddb.get_waiter("table_not_exists").wait(TableName=name)


def ensure_tables(ddb):
    for name, spec in TABLES.items():
        fix_key_schema(ddb, name, spec)
    for name, spec in TABLES.items():
        try:
            ddb.create_table(TableName=name, BillingMode="PROVISIONED", ProvisionedThroughput=CAPACITY, **spec)
            log(f"creating table {name} (free-tier capacity 5 read / 5 write) ...")
        except ClientError as e:
            if code(e) != "ResourceInUseException":
                raise
            log(f"table {name} already exists")
    for name in TABLES:
        ddb.get_waiter("table_exists").wait(TableName=name)
    for name in TABLES:
        make_free_tier(ddb, name)
    log("all 3 tables are ACTIVE")


def billing_mode(table) -> str:
    """On-demand tables report BillingModeSummary and/or 0 provisioned units."""
    mode = table.get("BillingModeSummary", {}).get("BillingMode")
    if mode:
        return mode
    rcu = table.get("ProvisionedThroughput", {}).get("ReadCapacityUnits", 0)
    return "PROVISIONED" if rcu else "PAY_PER_REQUEST"


def make_free_tier(ddb, name):
    """Switch an existing on-demand table (and its GSIs) to free-tier provisioned capacity."""
    table = ddb.describe_table(TableName=name)["Table"]
    if billing_mode(table) != "PAY_PER_REQUEST":
        return
    kwargs = {"TableName": name, "BillingMode": "PROVISIONED", "ProvisionedThroughput": CAPACITY}
    gsis = table.get("GlobalSecondaryIndexes", [])
    if gsis:
        kwargs["GlobalSecondaryIndexUpdates"] = [
            {"Update": {"IndexName": g["IndexName"], "ProvisionedThroughput": CAPACITY}} for g in gsis]
    try:
        ddb.update_table(**kwargs)
        log(f"switched {name} from on-demand to free-tier capacity")
        ddb.get_waiter("table_exists").wait(TableName=name)
        for _ in range(60):
            t = ddb.describe_table(TableName=name)["Table"]
            if t["TableStatus"] == "ACTIVE" and all(
                    g.get("IndexStatus") == "ACTIVE" for g in t.get("GlobalSecondaryIndexes", [])):
                break
            time.sleep(5)
    except ClientError as e:
        # AWS allows one billing-mode switch per table per 24 hours.
        log(f"could not switch {name} yet ({code(e)}); re-run setup later")


def resolve_role(iam, bucket, account, region, role_arn=None):
    if role_arn:
        return role_arn, False
    try:
        arn = iam.get_role(RoleName="LabRole")["Role"]["Arn"]
        log("using AWS Academy LabRole")
        return arn, False
    except ClientError:
        pass
    try:
        arn = iam.get_role(RoleName=ROLE_NAME)["Role"]["Arn"]
        log(f"using existing role {ROLE_NAME}")
        return arn, True
    except ClientError:
        pass
    trust = {"Version": "2012-10-17", "Statement": [{
        "Effect": "Allow", "Principal": {"Service": "lambda.amazonaws.com"}, "Action": "sts:AssumeRole"}]}
    arn = iam.create_role(RoleName=ROLE_NAME, AssumeRolePolicyDocument=json.dumps(trust))["Role"]["Arn"]
    policy = {"Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Action": ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"],
         "Resource": f"arn:aws:logs:{region}:{account}:*"},
        {"Effect": "Allow", "Action": ["s3:GetObject"], "Resource": f"arn:aws:s3:::{bucket}/{INCOMING_PREFIX}*"},
        {"Effect": "Allow", "Action": ["s3:PutObject"],
         "Resource": [f"arn:aws:s3:::{bucket}/rejected/*", f"arn:aws:s3:::{bucket}/review/*"]},
        {"Effect": "Allow", "Action": ["dynamodb:PutItem", "dynamodb:GetItem"],
         "Resource": f"arn:aws:dynamodb:{region}:{account}:table/test_events"},
    ]}
    iam.put_role_policy(RoleName=ROLE_NAME, PolicyName="ingestion-access", PolicyDocument=json.dumps(policy))
    log(f"created role {ROLE_NAME} (waiting for IAM to propagate)")
    time.sleep(10)
    return arn, True


def ensure_function(lam, role_arn):
    env = {"Variables": {"TEST_EVENTS_TABLE": "test_events", "REJECTED_PREFIX": "rejected/",
                         "REVIEW_PREFIX": "review/"}}
    zipped = lambda_zip()
    try:
        lam.get_function(FunctionName=FUNCTION_NAME)
        lam.update_function_code(FunctionName=FUNCTION_NAME, ZipFile=zipped)
        lam.get_waiter("function_updated").wait(FunctionName=FUNCTION_NAME)
        lam.update_function_configuration(FunctionName=FUNCTION_NAME, Role=role_arn, Environment=env)
        log(f"updated Lambda {FUNCTION_NAME}")
    except ClientError as e:
        if code(e) != "ResourceNotFoundException":
            raise
        for attempt in range(10):
            try:
                lam.create_function(
                    FunctionName=FUNCTION_NAME, Runtime="python3.12", Role=role_arn,
                    Handler="lambda_function.lambda_handler", Code={"ZipFile": zipped},
                    Timeout=30, MemorySize=256, Environment=env,
                    Description="CMPE272 Person 1: validate station status files and store accepted events",
                )
                break
            except ClientError as e2:
                if code(e2) == "InvalidParameterValueException" and attempt < 9:
                    time.sleep(5)  # role not assumable yet
                    continue
                raise
        log(f"created Lambda {FUNCTION_NAME}")
    lam.get_waiter("function_active_v2").wait(FunctionName=FUNCTION_NAME)
    return lam.get_function(FunctionName=FUNCTION_NAME)["Configuration"]["FunctionArn"]


def ensure_trigger(s3, lam, bucket, function_arn, account):
    try:
        lam.add_permission(
            FunctionName=FUNCTION_NAME, StatementId="s3-invoke-ingestion", Action="lambda:InvokeFunction",
            Principal="s3.amazonaws.com", SourceArn=f"arn:aws:s3:::{bucket}", SourceAccount=account)
    except ClientError as e:
        if code(e) != "ResourceConflictException":
            raise
    s3.put_bucket_notification_configuration(Bucket=bucket, NotificationConfiguration={
        "LambdaFunctionConfigurations": [{
            "Id": "ingest-status-files",
            "LambdaFunctionArn": function_arn,
            "Events": ["s3:ObjectCreated:*"],
            "Filter": {"Key": {"FilterRules": [
                {"Name": "prefix", "Value": INCOMING_PREFIX}, {"Name": "suffix", "Value": ".json"}]}},
        }]})
    log(f"trigger: s3://{bucket}/{INCOMING_PREFIX}*.json -> {FUNCTION_NAME}")


# ---------------------------------------------------------------------------

def session(args):
    s = boto3.session.Session(region_name=args.region) if args.region else boto3.session.Session()
    if not s.region_name:
        sys.exit("No AWS region set. Pass --region us-east-1 (or run `aws configure`).")
    return s


def default_bucket(account, region):
    return f"cmpe272-test-status-{account}-{region}"


def cmd_setup(args):
    s = session(args)
    region = s.region_name
    account = s.client("sts").get_caller_identity()["Account"]
    bucket = args.bucket or default_bucket(account, region)
    print(f"Setting up Person 1 resources in {region} (account {account})")
    s3, ddb, lam, iam = s.client("s3"), s.client("dynamodb"), s.client("lambda"), s.client("iam")

    ensure_bucket(s3, bucket, region)
    ensure_tables(ddb)
    role_arn, role_created = resolve_role(iam, bucket, account, region, args.role_arn)
    function_arn = ensure_function(lam, role_arn)
    ensure_trigger(s3, lam, bucket, function_arn, account)

    stream_arn = ddb.describe_table(TableName="test_events")["Table"].get("LatestStreamArn")
    config = {
        "region": region,
        "bucket": bucket,
        "upload_prefix": INCOMING_PREFIX,
        "rejected_prefix": "rejected/",
        "review_prefix": "review/",
        "tables": {
            "test_events": {"pk": "run_key", "sk": "event_id", "lsi": "reported_at_index", "stream_arn": stream_arn},
            "current_runs": {"pk": "unit_id", "sk": "run_id"},
            "alerts": {"pk": "alert_id", "gsi": "run_index (run_key, opened_at)"},
        },
        "lambda": {"name": FUNCTION_NAME, "arn": function_arn, "role_arn": role_arn, "role_created": role_created},
    }
    CONFIG_PATH.write_text(json.dumps(config, indent=2) + "\n")
    print(f"Done. Share {CONFIG_PATH.name} with your team (no secrets in it).")


def cmd_status(args):
    s = session(args)
    region = s.region_name
    account = s.client("sts").get_caller_identity()["Account"]
    bucket = args.bucket or default_bucket(account, region)
    s3, ddb, lam = s.client("s3"), s.client("dynamodb"), s.client("lambda")
    try:
        s3.head_bucket(Bucket=bucket)
        log(f"bucket {bucket}: OK")
    except ClientError:
        log(f"bucket {bucket}: MISSING")
    for name in TABLES:
        try:
            t = ddb.describe_table(TableName=name)["Table"]
            mode = billing_mode(t)
            cap = t.get("ProvisionedThroughput", {})
            mode_txt = ("on-demand (billed per request)" if mode == "PAY_PER_REQUEST" else
                        f"free-tier provisioned {cap.get('ReadCapacityUnits')}R/{cap.get('WriteCapacityUnits')}W")
            log(f"table {name}: {t['TableStatus']}, {mode_txt}, {t.get('ItemCount', 0)} items (approx.)")
        except ClientError:
            log(f"table {name}: MISSING")
    try:
        lam.get_function(FunctionName=FUNCTION_NAME)
        log(f"lambda {FUNCTION_NAME}: OK")
    except ClientError:
        log(f"lambda {FUNCTION_NAME}: MISSING")


def cmd_teardown(args):
    if not args.yes:
        sys.exit("This deletes the bucket (and every file in it), all 3 tables and the Lambda. Re-run with --yes.")
    s = session(args)
    region = s.region_name
    account = s.client("sts").get_caller_identity()["Account"]
    bucket = args.bucket or default_bucket(account, region)
    s3r, ddb, lam, iam = s.resource("s3"), s.client("dynamodb"), s.client("lambda"), s.client("iam")

    try:
        b = s3r.Bucket(bucket)
        b.object_versions.delete()
        b.objects.all().delete()
        b.delete()
        log(f"deleted bucket {bucket}")
    except ClientError as e:
        log(f"bucket: {code(e)}")
    for name in TABLES:
        try:
            ddb.delete_table(TableName=name)
            log(f"deleted table {name}")
        except ClientError as e:
            log(f"table {name}: {code(e)}")
    try:
        lam.delete_function(FunctionName=FUNCTION_NAME)
        log(f"deleted Lambda {FUNCTION_NAME}")
    except ClientError as e:
        log(f"lambda: {code(e)}")
    try:
        iam.delete_role_policy(RoleName=ROLE_NAME, PolicyName="ingestion-access")
        iam.delete_role(RoleName=ROLE_NAME)
        log(f"deleted role {ROLE_NAME}")
    except ClientError:
        pass  # LabRole / --role-arn roles are never deleted


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["setup", "status", "teardown"])
    p.add_argument("--region")
    p.add_argument("--bucket", help="bucket name (default cmpe272-test-status-<account>-<region>)")
    p.add_argument("--role-arn", help="existing Lambda execution role to use")
    p.add_argument("--yes", action="store_true", help="confirm teardown")
    args = p.parse_args(argv)
    {"setup": cmd_setup, "status": cmd_status, "teardown": cmd_teardown}[args.command](args)


if __name__ == "__main__":
    main()
