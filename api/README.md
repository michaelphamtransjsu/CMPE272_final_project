# Person 3 — Backend REST API

## Enterprise Test Operations & Monitoring Platform

This directory contains the backend REST API for the CMPE 272 Enterprise Test Operations & Monitoring Platform.

The API acts as the communication layer between the project's test-monitoring data and the React dashboard.

Person 1 provides accepted test-event data, Person 2 provides current-run and alert data, and this API exposes that information to Person 4's dashboard through REST endpoints.

---

## Architecture

```text
Person 1 — Ingestion
        |
        | test_events
        v
Person 2 — Monitoring
        |
        | current_runs + alerts
        v
Person 3 — FastAPI REST API
        |
        | HTTP / JSON
        v
Person 4 — React Dashboard

The API currently supports two data-source modes:
Local JSON files
       |
       v
   database.py
       |
       v
    FastAPI

or

AWS DynamoDB
       |
       v
   database.py
       |
       v
    FastAPI

Local mode allows the API and dashboard to be developed and tested without requiring AWS access.
Technology Stack
- Python
- FastAPI
- Uvicorn
- boto3
- AWS DynamoDB
- Pytest
- HTTPX
- REST / JSON
API Endpoints
GET /runs
Returns the current state of all test runs.

Example:
{
  "runs": [
    {
      "unit_id": "CT-007",
      "run_id": "RUN-1042",
      "state": "failed",
      "step": "memory_check",
      "last_reported_at": "2026-11-28T18:03:00Z",
      "last_received_at": "2026-11-28T18:03:03Z",
      "last_event_id": "EVT-003"
    }
  ]
}

GET /runs/{run_id}/history
Returns all accepted events belonging to a specific test run.

Events are sorted chronologically using reported_at.

Example request:
GET /runs/RUN-1044/history

An unknown run returns:
404 Not Found

GET /alerts
Returns monitoring alerts generated for test runs.

Example:
{
  "alerts": [
    {
      "alert_id": "ALT-example",
      "run_id": "RUN-1042",
      "reason": "test_failed",
      "opened_at": "2026-11-28T18:03:03Z",
      "resolved_at": null,
      "step": "memory_check",
      "error_code": "MEMORY_CHECK_FAILED"
    }
  ]
}

GET /metrics
Calculates dashboard analytics from test-event history.

Returned metrics include:
- Pass rate
- Average test duration
- Average upload delay
- Failure counts by error code
Example:
{
  "pass_rate_pct": 40.0,
  "average_duration_seconds": 740.4,
  "average_upload_delay_seconds": 3.0,
  "failure_counts_by_code": {
    "CHECKSUM_MISMATCH": 1,
    "POWER_FAULT": 2
  }
}

Pass rate considers completed runs only.

Average test duration is calculated from the first running event to the final passed or failed event.

Upload delay is calculated as:
received_at - reported_at

Failure counts represent distinct failed runs grouped by their final error code.
Project Structure
api/
├── main.py
├── database.py
├── metrics.py
├── requirements.txt
├── README.md
│
├── output/
│   ├── runs.json
│   ├── alerts.json
│   ├── history.json
│   └── metrics.json
│
└── tests/
    └── test_api.py

main.py
Defines the FastAPI application and REST endpoints.
database.py
Handles data access.

It supports:
- Local JSON data
- AWS DynamoDB
metrics.py
Calculates dashboard analytics including pass rate, duration, upload delay, and recurring failure counts.
output/
Contains example responses from each API endpoint for frontend development and testing.
tests/
Contains automated API tests.
Local Setup
Create and activate a Python virtual environment:
python3 -m venv .venv
source .venv/bin/activate

Install dependencies:
pip install -r requirements.txt

Start the API:
uvicorn main:app --reload

The API will run at:
http://127.0.0.1:8000

Interactive Swagger documentation is available at:
http://127.0.0.1:8000/docs

Data Source Configuration
The API uses local JSON data by default.
DATA_SOURCE=local

Local data comes from:
monitoring/output/current_runs.json
monitoring/output/alerts.json
ingestion/output/accepted_events_sample.json

To use AWS DynamoDB:
DATA_SOURCE=aws uvicorn main:app --reload

The default AWS configuration is:
Region: us-west-1

Tables:
current_runs
alerts
test_events

AWS credentials are intentionally not stored in the repository.
Dashboard Integration
Person 4's React dashboard can connect to this API by setting:
VITE_API_BASE_URL=http://127.0.0.1:8000

The dashboard then requests:
GET /runs
GET /alerts
GET /metrics
GET /runs/{run_id}/history

CORS support is enabled in FastAPI so the local React development server can communicate with the API.

Local integration was verified using the dashboard's LIVE API mode.
Automated Tests
Run:
pytest -v

The automated test suite verifies:
- API health endpoint
- Run retrieval
- Alert retrieval
- Existing run history
- Chronological event ordering
- 404 response for unknown runs
- Metrics calculations
Current result:
7 passed

Example API Responses
Example responses are available in:
api/output/

These files allow frontend development and API-contract verification without requiring the backend server to be running.
Security
AWS credentials, access keys, passwords, and .env files must not be committed to GitHub.

The API reads AWS authentication through the standard AWS credential environment when DynamoDB mode is enabled.