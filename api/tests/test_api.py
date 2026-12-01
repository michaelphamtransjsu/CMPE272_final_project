import sys
from pathlib import Path

from fastapi.testclient import TestClient


API_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(API_DIR))

from main import app


client = TestClient(app)


def test_root():
    response = client.get("/")

    assert response.status_code == 200

    assert response.json() == {
        "message": "Enterprise Test Operations API is running"
    }


def test_get_runs():
    response = client.get("/runs")

    assert response.status_code == 200

    data = response.json()

    assert "runs" in data
    assert isinstance(data["runs"], list)
    assert len(data["runs"]) > 0


def test_get_alerts():
    response = client.get("/alerts")

    assert response.status_code == 200

    data = response.json()

    assert "alerts" in data
    assert isinstance(data["alerts"], list)


def test_existing_run_history():
    response = client.get("/runs/RUN-1044/history")

    assert response.status_code == 200

    data = response.json()

    assert data["run_id"] == "RUN-1044"
    assert "events" in data
    assert len(data["events"]) > 0


def test_history_is_chronological():
    response = client.get("/runs/RUN-1044/history")

    assert response.status_code == 200

    events = response.json()["events"]

    timestamps = [
        event["reported_at"]
        for event in events
    ]

    assert timestamps == sorted(timestamps)


def test_unknown_run_returns_404():
    response = client.get(
        "/runs/RUN-DOES-NOT-EXIST/history"
    )

    assert response.status_code == 404

    assert response.json()["detail"] == (
        "Run RUN-DOES-NOT-EXIST not found"
    )


def test_metrics():
    response = client.get("/metrics")

    assert response.status_code == 200

    data = response.json()

    assert data["pass_rate_pct"] == 40
    assert data["average_duration_seconds"] == 740.4
    assert data["average_upload_delay_seconds"] == 3

    assert data["failure_counts_by_code"] == {
        "CHECKSUM_MISMATCH": 1,
        "POWER_FAULT": 2
    }