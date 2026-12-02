
# TestOps — Project Cheesecake

**CMPE 272: Enterprise Software | Enterprise Test Operations & Monitoring Platform**  
**Component:** Person 4 — Dashboard and End-to-End Demonstration

## Overview

TestOps is a React dashboard designed to help test engineers monitor test executions, investigate failures, inspect chronological event histories, track operational alerts and analyze system performance.

The dashboard supports both independent mock-data development and integration with the team's FastAPI backend.

## Project Status

Last updated: December 1, 2026.

| Milestone | Status |
| --- | --- |
| React dashboard development | Complete |
| Mock data integration | Complete |
| Manual mock verification | 7/7 passed |
| Automated frontend tests | 6/6 passed |
| Production build | Successful |
| Local FastAPI integration | Complete |
| API endpoint connectivity | 4/4 verified |
| Local integration checks | 8/8 passed |
| Actual API outage handling | Verified |
| Automatic API recovery | Verified |
| Alert identifier CSS fix | Implemented and retested |
| Final branch regression tests | 6/6 passed |
| Final branch production build | Successful |
| Related alerts visual verification | Passed |
| Screenshot link validation | 51/51 valid |
| AWS-connected verification | Pending |
| Integrated end-to-end demonstration | Pending |

## Technology Stack

- React 18
- Vite 6
- JavaScript
- CSS
- REST API and Fetch API
- Node.js built-in test runner
- FastAPI backend developed by Person 3

## System Architecture

```text
Status File Generator
        |
        v
AWS S3 / Ingestion Lambda
        |
        v
DynamoDB / Monitoring Lambda
        |
        v
FastAPI REST API
        |
        v
React TestOps Dashboard
```

The frontend communicates exclusively with the REST API. AWS credentials and direct database access are not required by the dashboard.

## Dashboard Features

- Five test states: queued, running, passed, failed and stalled.
- Current test execution table.
- Search by unit ID, run ID and test step.
- Status-based filtering.
- Chronological run event history.
- Progress indicators and error codes.
- Active and resolved alerts.
- Alert filtering and related-run navigation.
- Pass rate, average duration and average upload delay.
- Failure analytics by error code.
- Automatic polling every five seconds by default.
- Manual refresh.
- Last successful refresh timestamp.
- Empty-data and null-metric handling.
- Preservation of previously retrieved data during API outages.
- Automatic recovery when the API becomes available again.
- Responsive wrapping of long alert identifiers.

## Running the Dashboard in Mock Mode

Prerequisites: Node.js 20 or later and npm.

From the repository root:

```bash
cd dashboard
npm ci
npm run dev
```

Open the URL displayed by Vite, normally:

http://localhost:5173

Mock mode does not require AWS credentials or a running backend.

Available mock scenarios:

- Standard / failed run
- Empty data
- API unavailable

## Running with the Local FastAPI Backend

Open a terminal and navigate to the API directory.

```bash
cd api
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
DATA_SOURCE=local uvicorn main:app --reload
```

The backend runs at:

http://127.0.0.1:8000

Swagger documentation:

http://127.0.0.1:8000/docs

Keep the backend terminal running.

In a separate terminal, navigate to the dashboard directory and create the environment configuration.

```bash
cp .env.example .env
```

Configure `.env`:

```dotenv
VITE_API_BASE_URL=http://127.0.0.1:8000
VITE_REFRESH_MS=5000
```

Start the dashboard:

```bash
npm ci
npm run dev
```

The dashboard displays LIVE API when configured to use the REST API.

The backend must permit CORS requests from the frontend origin. Local CORS compatibility was successfully verified.

## REST API Endpoints

| Endpoint | Purpose |
| --- | --- |
| GET /runs | Current test executions |
| GET /runs/{run_id}/history | Chronological event history |
| GET /alerts | Active and resolved alerts |
| GET /metrics | Aggregate analytics |

All four endpoints returned HTTP 200 OK during local integration testing.

## Local Integration Results

The dashboard was successfully connected to Person 3's FastAPI implementation using local synthetic backend data.

The following checks were verified:

1. FastAPI server startup.
2. React-to-FastAPI connectivity.
3. All four API endpoints responding.
4. CORS compatibility.
5. Automatic API polling.
6. Rendering backend responses.
7. Actual backend outage handling.
8. Automatic recovery after backend restart.

No changes to the frontend API client were required.

A minor CSS refinement was implemented to prevent long alert identifiers from overflowing their containers.

## Automated Testing

From the dashboard directory:

```bash
npm test
```

Latest result:

- Tests: 6
- Passed: 6
- Failed: 0
- Skipped: 0

The automated suite verifies data handling and mock fixtures. Browser behavior and local HTTP integration were verified separately through manual testing.

## Production Build

```bash
npm run build
```

The production build completed successfully after the CSS refinement, with 34 modules transformed.

## Testing Evidence

- [Testing report](output/test_results.md)
- [Demo walkthrough](output/demo_walkthrough.md)
- [Mock verification screenshots](output/screenshots/)
- [Local API integration screenshots](output/screenshots/local_api/)

## Known Limitations

During local integration, some monitoring records and event histories represented different synthetic datasets. For example, RUN-1044 appeared as running in the current-run response while its latest historical event reported a failure.

The frontend displays the data returned by the backend rather than independently recalculating monitoring states.

Consistency must be verified against the integrated AWS-connected backend.

Local HTTP integration does not establish successful AWS-connected end-to-end operation.

## Integrated End-to-End Demonstration

The following scenarios require final verification with the integrated system:

1. Queued to running to passed.
2. Failed execution and failure alert.
3. Stalled execution and recovery.
4. Duplicate and out-of-order events.
5. Malformed JSON rejection and preservation of the last valid state.

The dashboard is prepared to display the resulting states, histories, alerts and analytics.

## Project Structure

```text
dashboard/
├── input/
│   └── histories/
├── src/
│   ├── main.jsx
│   ├── api.js
│   ├── model.js
│   └── style.css
├── tests/
├── output/
│   ├── screenshots/
│   │   └── local_api/
│   ├── test_results.md
│   └── demo_walkthrough.md
├── .env.example
├── .gitignore
├── package.json
├── package-lock.json
├── index.html
├── REQUIREMENTS.md
└── README.md
```

## Security and Configuration

Do not commit:

- .env files containing local configuration
- AWS credentials or access tokens
- node_modules/
- dist/
- .DS_Store

Vite environment variables are publicly accessible in the compiled frontend and must not contain secrets.

To return to mock mode, clear VITE_API_BASE_URL and restart Vite.

## Component Ownership

Person 4 is responsible for dashboard development, frontend API consumption, polling, frontend testing, documentation and coordination of the end-to-end demonstration.

Ingestion, AWS infrastructure, monitoring logic, incident generation, backend analytics and API deployment are handled by the corresponding team members.
