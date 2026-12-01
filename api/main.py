from fastapi import FastAPI


app = FastAPI(
    title="Enterprise Test Operations API",
    version="1.0.0"
)


@app.get("/")
def root():
    return {
        "message": "Enterprise Test Operations API is running"
    }


@app.get("/runs")
def get_runs():
    runs = [
        {
            "unit_id": "CT-007",
            "run_id": "RUN-001",
            "state": "failed",
            "step": "memory_check",
            "last_event_id": "EVT-002",
            "last_received_at": "2026-11-29T18:05:00Z"
        },
        {
            "unit_id": "CT-007",
            "run_id": "RUN-002",
            "state": "running",
            "step": "first test stage",
            "last_event_id": "EVT-001",
            "last_received_at": "2026-11-29T18:15:00Z"
        }
    ]

    return {
        "runs": runs
    }