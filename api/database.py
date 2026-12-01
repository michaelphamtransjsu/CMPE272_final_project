import json
import os
from pathlib import Path

import boto3


# --------------------------------------------------
# Project paths
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent

CURRENT_RUNS_FILE = (
    PROJECT_ROOT / "monitoring" / "output" / "current_runs.json"
)

ALERTS_FILE = (
    PROJECT_ROOT / "monitoring" / "output" / "alerts.json"
)

EVENTS_FILE = (
    PROJECT_ROOT
    / "ingestion"
    / "output"
    / "accepted_events_sample.json"
)


# --------------------------------------------------
# Configuration
# --------------------------------------------------

DATA_SOURCE = os.getenv("DATA_SOURCE", "local")

AWS_REGION = os.getenv("AWS_REGION", "us-west-1")

CURRENT_RUNS_TABLE = os.getenv(
    "CURRENT_RUNS_TABLE",
    "current_runs"
)

ALERTS_TABLE = os.getenv(
    "ALERTS_TABLE",
    "alerts"
)

TEST_EVENTS_TABLE = os.getenv(
    "TEST_EVENTS_TABLE",
    "test_events"
)


# --------------------------------------------------
# Helper functions
# --------------------------------------------------

def load_json_file(file_path):
    with open(file_path, "r") as file:
        return json.load(file)


def get_dynamodb():
    return boto3.resource(
        "dynamodb",
        region_name=AWS_REGION
    )


# --------------------------------------------------
# Runs
# --------------------------------------------------

def get_runs():
    if DATA_SOURCE == "local":
        data = load_json_file(CURRENT_RUNS_FILE)
        return data["runs"]

    dynamodb = get_dynamodb()
    table = dynamodb.Table(CURRENT_RUNS_TABLE)

    response = table.scan()

    return response.get("Items", [])


# --------------------------------------------------
# Alerts
# --------------------------------------------------

def get_alerts():
    if DATA_SOURCE == "local":
        data = load_json_file(ALERTS_FILE)
        return data["alerts"]

    dynamodb = get_dynamodb()
    table = dynamodb.Table(ALERTS_TABLE)

    response = table.scan()

    return response.get("Items", [])


# --------------------------------------------------
# Events
# --------------------------------------------------

def get_events():
    if DATA_SOURCE == "local":
        data = load_json_file(EVENTS_FILE)
        return data["events"]

    dynamodb = get_dynamodb()
    table = dynamodb.Table(TEST_EVENTS_TABLE)

    response = table.scan()

    return response.get("Items", [])