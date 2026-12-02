from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from database import (
    get_runs as database_get_runs,
    get_alerts as database_get_alerts,
    get_events
)

from metrics import calculate_metrics


app = FastAPI(
    title="Enterprise Test Operations API",
    version="1.0.0"
)


# --------------------------------------------------
# CORS
# --------------------------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["*"],
)


# --------------------------------------------------
# Health check
# --------------------------------------------------

@app.get("/")
def root():
    return {
        "message": "Enterprise Test Operations API is running"
    }


# --------------------------------------------------
# Runs
# --------------------------------------------------

@app.get("/runs")
def get_runs():

    runs = database_get_runs()

    return {
        "runs": runs
    }


# --------------------------------------------------
# Alerts
# --------------------------------------------------

@app.get("/alerts")
def get_alerts():

    alerts = database_get_alerts()

    return {
        "alerts": alerts
    }


# --------------------------------------------------
# Run history
# --------------------------------------------------

@app.get("/runs/{run_id}/history")
def get_run_history(run_id: str):

    events = get_events()

    matching_events = [
        event
        for event in events
        if event["run_id"] == run_id
    ]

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


# --------------------------------------------------
# Metrics
# --------------------------------------------------

@app.get("/metrics")
def get_metrics():

    events = get_events()

    return calculate_metrics(events)