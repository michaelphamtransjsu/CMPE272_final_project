import json
from pathlib import Path

from fastapi import FastAPI, HTTPException

from metrics import calculate_metrics


app = FastAPI(
    title="Enterprise Test Operations API",
    version="1.0.0"
)


# Find the root folder of our project.
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Person 2's sample output files.
CURRENT_RUNS_FILE = PROJECT_ROOT / "monitoring" / "output" / "current_runs.json"
ALERTS_FILE = PROJECT_ROOT / "monitoring" / "output" / "alerts.json"
EVENTS_FILE = PROJECT_ROOT / "ingestion" / "output" / "accepted_events_sample.json"


@app.get("/")
def root():
    return {
        "message": "Enterprise Test Operations API is running"
    }


@app.get("/runs")
def get_runs():
    with open(CURRENT_RUNS_FILE, "r") as file:
        data = json.load(file)

    return data


@app.get("/alerts")
def get_alerts():
    with open(ALERTS_FILE, "r") as file:
        data = json.load(file)

    return data


@app.get("/runs/{run_id}/history")
def get_run_history(run_id: str):

    with open(EVENTS_FILE, "r") as file:
        data = json.load(file)

    all_events = data["events"]

    matching_events = []

    for event in all_events:
        if event["run_id"] == run_id:
            matching_events.append(event)

    if not matching_events:
        raise HTTPException(
            status_code=404,
            detail=f"Run {run_id} not found"
        )

    matching_events.sort(
        key=lambda event: event["reported_at"]
    )

    return {
        "run_id": run_id,
        "events": matching_events
    }


@app.get("/metrics")
def get_metrics():
    with open(EVENTS_FILE, "r") as file:
        data = json.load(file)

    events = data["events"]

    metrics = calculate_metrics(events)

    return metrics