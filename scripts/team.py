"""AWS target shared by the deployment and demo commands."""

from pathlib import Path

import boto3

ROOT = Path(__file__).resolve().parents[1]
PROFILE = "cmpe272"
ACCOUNT = "215038508059"
REGION = "us-west-1"


def team_session():
    session = boto3.Session(profile_name=PROFILE, region_name=REGION)
    identity = session.client("sts").get_caller_identity()
    if identity["Account"] != ACCOUNT:
        raise RuntimeError(f"Profile {PROFILE} returned account {identity['Account']}. Expected {ACCOUNT}.")
    print(f"AWS account {ACCOUNT}, region {REGION}, profile {PROFILE}", flush=True)
    return session
