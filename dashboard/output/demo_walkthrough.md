
# TestOps — Dashboard and End-to-End Demo Walkthrough

**Project:** Project Cheesecake  
**Course:** CMPE 272 — Enterprise Software  
**Component:** Person 4 — Dashboard and End-to-End Demonstration  
**Last updated:** December 1, 2026

## 1. Demonstration Objective

Demonstrate how a test engineer can monitor test executions, investigate failures, inspect chronological event histories, understand operational alerts and review aggregate performance metrics through a centralized React dashboard.

The dashboard consumes four REST API endpoints provided by the FastAPI backend and automatically refreshes operational information without requiring a browser reload.

## 2. Demonstration Readiness

| Component | Status |
| --- | --- |
| React dashboard | Complete |
| Mock data integration | Complete |
| Manual mock verification | 7/7 passed |
| Automated frontend tests | 6/6 passed |
| Production build | Successful |
| Local FastAPI integration | Complete |
| REST API endpoint verification | 4/4 passed |
| Local integration checks | 8/8 passed |
| Actual API outage and recovery | Verified |
| Alert identifier wrapping | Implemented and retested |
| AWS-connected verification | Pending |
| Five integrated scenarios | Pending |

Local frontend and API integration have been successfully demonstrated using synthetic test data. AWS-connected operation requires separate verification.

## 3. System Architecture

The platform consists of four collaborating components:

1. Status-file ingestion and event storage.
2. Monitoring, state calculation and alert generation.
3. REST API and backend analytics.
4. React dashboard and end-to-end demonstration.

The dashboard accesses the FastAPI REST API rather than communicating directly with AWS services.

## 4. Launching the Dashboard in Mock Mode

From the repository root:

```bash
cd dashboard
npm ci
npm run dev
```

Open the URL displayed by Vite, normally:

http://localhost:5173

Ensure VITE_API_BASE_URL is unset or blank.

The dashboard header should display LOCAL MOCK.

No AWS credentials or backend server are required.

## 5. Mock Dashboard Demonstration

### 5.1 Operations Overview

Select Standard / failed run from the mock scenario dropdown.

The dashboard displays:

| Indicator | Expected value |
| --- | --- |
| Total executions | 8 |
| Queued | 1 |
| Running | 2 |
| Passed | 3 |
| Failed | 1 |
| Stalled | 1 |
| Pass rate | 75% |
| Average duration | 7m 45s |
| Average upload delay | 3s |
| Active alerts | 2 |
| Total incidents | 3 |
| Failure code | MEM_TIMEOUT |

Explain that the dashboard derives run and alert counts from the returned lists, while performance metrics are provided by the backend analytics endpoint or its mock equivalent.

### 5.2 Failed Execution

1. Select CT-010 / RUN-1045.
2. Scroll to the Run timeline.
3. Inspect the chronological queued, running and failed events.
4. Identify the failed memory check step.
5. Show the reported progress of 40%.
6. Identify the MEM_TIMEOUT error code.
7. Inspect the related active failure alert ALT-002.

**Observed result:** PASS.

Evidence: [Failed run inspection](screenshots/01_failed_run.png)

### 5.3 Stalled Execution

1. Select CT-007 / RUN-1042.
2. Identify the stalled current state.
3. Inspect the most recent station-reported running event.
4. Identify the related missing-update alert.

Explain that stalled is inferred by the monitoring service. It is not a status directly reported by the test station.

The mock data demonstrates an existing stalled record, not real-time stall detection.

Evidence: [Stalled state](screenshots/testing%20stalled.png)

### 5.4 Search and State Filtering

Search for CT-010.

Expected result: Only its matching execution remains visible.

Search for XY-999.

Expected result: No matching runs.

Clear the search field and verify each state filter.

| State | Expected count |
| --- | --- |
| Queued | 1 |
| Running | 2 |
| Passed | 3 |
| Failed | 1 |
| Stalled | 1 |

**Observed result:** PASS.

Evidence:

- [Matching search](screenshots/07_search_match.png)
- [No matching runs](screenshots/08_search_no_match.png)
- [Queued](screenshots/testing%20queued.png)
- [Running](screenshots/testing%20running.png)
- [Passed](screenshots/testing%20passed.png)
- [Failed](screenshots/testing%20failed.png)
- [Stalled](screenshots/testing%20stalled.png)

### 5.5 Alert Filtering

Select the available alert filters:

- All alerts: 3 incidents.
- Active: 2 incidents.
- Resolved: 1 incident.

Inspect the opening and resolution timestamps.

**Observed result:** PASS.

Evidence: [Alert filtering](screenshots/Alert%20filtering.png)

### 5.6 Empty Data

Select Empty data from the mock scenario dropdown.

Verify that:

- All run counts display zero.
- The execution table displays an empty state.
- No execution remains selected.
- Alerts are empty.
- No failure codes are displayed.
- Null numeric metrics display Unavailable.

**Observed result:** PASS.

Evidence: [Empty data](screenshots/02_empty_data.png)

### 5.7 Simulated API Outage

Return to Standard / failed run and allow the dashboard to retrieve its mock data.

Switch the scenario to API unavailable.

Verify that:

- An API warning appears.
- Previously retrieved runs, metrics and alerts remain available.
- Selected run history is retained where available.
- Stale data is not presented as newly refreshed data.

Return to Standard / failed run and verify recovery.

**Observed result:** PASS.

Evidence:

- [Outage overview](screenshots/03_api_outage_overview.png)
- [Outage history](screenshots/04_api_outage_history.png)

### 5.8 Automatic Refresh

Observe the last successful refresh timestamp without manually refreshing the browser.

The dashboard should continue polling with a configurable delay of five seconds by default.

**Observed result:** PASS.

Evidence:

- [Before refresh](screenshots/05_refresh_before.png)
- [After refresh](screenshots/06_refresh_after.png)

## 6. Local FastAPI Integration

Local frontend-backend integration was successfully performed on December 1, 2026, using Person 3's FastAPI implementation and local synthetic backend data.

No changes to the frontend API client were necessary.

### 6.1 Start the Backend

Use a repository checkout containing the backend implementation.

From the repository root:

```bash
cd api
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
DATA_SOURCE=local uvicorn main:app --reload
```

The backend should run at:

http://127.0.0.1:8000

Open Swagger documentation:

http://127.0.0.1:8000/docs

Keep the backend terminal running.

Evidence: [Swagger API](screenshots/local_api/01_swagger.png)

### 6.2 Configure the Dashboard

Open a second terminal and navigate to the dashboard directory.

```bash
cd dashboard
npm ci
cp .env.example .env
```

Configure the environment file:

```dotenv
VITE_API_BASE_URL=http://127.0.0.1:8000
VITE_REFRESH_MS=5000
```

Start the frontend:

```bash
npm run dev
```

Open the Vite URL.

Verify that the dashboard displays LIVE API and receives backend responses.

The LIVE API label indicates API configuration; successful HTTP responses confirm connectivity.

Evidence: [API-connected overview](screenshots/local_api/02_live_overview.png)

### 6.3 Verify REST API Endpoints

| Endpoint | Observed HTTP result |
| --- | --- |
| GET /runs | 200 OK |
| GET /runs/{run_id}/history | 200 OK |
| GET /alerts | 200 OK |
| GET /metrics | 200 OK |

All four endpoints responded successfully.

Repeated HTTP requests were observed in the FastAPI terminal, confirming automatic polling.

Evidence: [HTTP verification](screenshots/local_api/05_http_verification.png)

### 6.4 Inspect Backend Analytics

The local backend returned the following values:

| Indicator | Observed value |
| --- | --- |
| Current executions | 3 |
| Running | 1 |
| Passed | 1 |
| Failed | 1 |
| Backend-reported pass rate | 40% |
| Average duration | 12m 20s |
| Average upload delay | 3s |
| Active alerts | 1 |
| Resolved alerts | 1 |
| POWER_FAULT | 2 |
| CHECKSUM_MISMATCH | 1 |

These values represent synthetic local backend data, not production or live AWS measurements.

### 6.5 Inspect Run History

Select CT-008 / RUN-1044.

Inspect the chronological event timeline and identify:

- Five historical events.
- Final reported progress of 67%.
- Failed historical event.
- CHECKSUM_MISMATCH error code.
- Related resolved missing-update alert.

**Observed result:** The history, progress, error code and alert information were successfully rendered.

Evidence:

- [Run timeline and alerts](screenshots/local_api/03_live_details.png)
- [Historical failure](screenshots/local_api/04_failure_history.png)

### 6.6 Known Sample Data Inconsistency

During local integration, RUN-1044 appeared as running in the monitoring response while its latest historical event reported a failure.

RUN-1042 also exhibited a difference between its current state and historical events.

The timestamps in the monitoring and ingestion samples differed.

These observations indicate a likely mismatch between local synthetic datasets. The dashboard displays the corresponding API responses without modifying backend-calculated states.

Data consistency must be verified during AWS-connected integration.

## 7. Actual Backend Outage and Recovery

### 7.1 Simulate an Actual Backend Disconnection

With the dashboard running in LIVE API mode, stop FastAPI using Ctrl+C in the backend terminal.

Do not stop the React development server.

Allow the next dashboard polling attempt to occur.

Expected behavior:

- A visible API warning appears.
- Previous successful metrics remain visible.
- Existing run and alert information is preserved where available.
- The frontend remains accessible.
- No silent fallback to synthetic mock data occurs.

**Observed result:** PASS.

Evidence: [Actual API outage](screenshots/local_api/06_api_outage.png)

### 7.2 Automatic Recovery

Restart FastAPI:

```bash
DATA_SOURCE=local uvicorn main:app --reload
```

Return to the dashboard without manually reloading the browser.

Expected behavior:

- API requests resume successfully.
- Error warnings disappear.
- The latest successful refresh timestamp advances.
- Backend information becomes available again.

**Observed result:** PASS.

Evidence:

- [Recovery overview](screenshots/local_api/07_recovery_overview.png)
- [Recovery history](screenshots/local_api/08_recovery_history.png)

## 8. Responsive Alert Identifier Refinement

Long backend-generated alert identifiers were found to overflow their containers at narrower browser widths.

The stylesheet was updated to allow long identifiers to wrap while preserving the existing layout.

Long identifiers were visually confirmed to wrap correctly in the Alerts & Incidents panel. The Related Alerts container was also visually verified successfully on the final branch.

Evidence: [Alert identifier wrapping](screenshots/local_api/09_alert_wrapping.png)

## 9. Automated Testing and Production Build

From the dashboard directory:

```bash
npm test
npm run build
```

The automated suite verifies:

1. Empty lists and null analytics.
2. Coverage of all five test states and unique run IDs.
3. Chronological failed-run history and related alerts.
4. Preservation of successful data during an outage.
5. Rejection of invalid API response envelopes.
6. Consistency of mock analytics and event history.

Results following the CSS refinement:

| Verification | Result |
| --- | --- |
| Automated tests | 6/6 passed |
| Failed tests | 0 |
| Skipped tests | 0 |
| Production build | Successful |
| Modules transformed | 34 |
| Vite version | 6.4.6 |
| Build duration | 267 ms |

These tests were executed in the local integration checkout. Final branch verification passed with 6/6 tests and a successful production build in 389 ms.

The automated test suite verifies frontend logic and fixtures, not automated browser interactions.

Evidence:

- [Regression tests](screenshots/local_api/10_regression_tests.png)
- [Production build](screenshots/local_api/11_production_build.png)

Full results: [Testing report](test_results.md)

## 10. AWS-Connected Demo Preparation

The frontend has already demonstrated successful HTTP integration with the backend.

For the final integrated demonstration, the backend must retrieve actual records from the project's DynamoDB tables.

### Team Responsibilities

| Component owner | Required preparation |
| --- | --- |
| Person 1 — Ingestion | Provide working event generation, S3 uploads and ingestion logs |
| Person 2 — Monitoring | Deploy monitoring functions, populate current_runs and alerts, confirm stall thresholds |
| Person 3 — API | Provide an accessible AWS-connected FastAPI service and verify its endpoints |
| Person 4 — Dashboard | Configure API access, verify dashboard responses, coordinate the integrated demo and capture evidence |

Configure the dashboard with the accessible API root provided by Person 3.

```dotenv
VITE_API_BASE_URL=REPLACE_WITH_ACTUAL_API_ROOT
VITE_REFRESH_MS=5000
```

Restart Vite after modifying the environment configuration.

If the backend runs locally using authorized AWS access, the API root may remain http://127.0.0.1:8000.

The frontend does not require direct AWS credentials.

Before starting the demonstration, verify successful responses from all four API endpoints.

## 11. Mandatory Integrated End-to-End Scenarios

All scenarios in this section remain pending until executed against the integrated system.

Use unique run IDs and event IDs for each rehearsal. Coordinate actual upload commands with Person 1 and monitoring settings with Person 2.

After each upload, allow ingestion, monitoring and API processing to complete. Observe the dashboard during its next successful polling cycle.

Do not manually reload the browser when demonstrating automatic updates.

### E2E-01 — Normal Test Execution

**Objective:** Demonstrate a successful execution lifecycle.

**Input:**

Upload three valid events for a new run:

| Event | Reported status | Progress |
| --- | --- | --- |
| First | queued | 0% |
| Second | running | 40% |
| Third | passed | 100% |

Maintain the same run and unit identifiers. Use distinct event IDs and increasing reported timestamps.

**Expected result:**

- One execution appears in the current-run table.
- The state progresses from queued to running to passed.
- The timeline retains exactly three chronological events.
- Final progress displays 100%.

**Evidence to capture:**

- e01_queued.png
- e01_running.png
- e01_passed.png

**Status:** PENDING.

### E2E-02 — Failed Execution

**Objective:** Demonstrate failure identification and alert generation.

**Input:**

Upload a running event followed by a failed event for a separate new run. Include a supported failure code, such as MEM_TIMEOUT.

**Expected result:**

- The current run state changes to failed.
- The failed step appears in the timeline.
- The reported error code is visible.
- Exactly one failure alert is generated for the incident.
- Failure analytics reflect the corresponding error code.

Compare analytics against the pre-test baseline.

**Evidence to capture:**

- e02_failed_run.png
- e02_failure_alert.png

**Status:** PENDING.

### E2E-03 — Stalled Execution and Recovery

**Objective:** Demonstrate missing-update detection and incident resolution.

**Input:**

1. Upload a running event for a new execution.
2. Stop sending updates.
3. Allow the monitoring service to detect a stall using its configured thresholds.
4. Upload a fresh running update using a new event ID.

Confirm the deployed stall timeout and consecutive check count with Person 2. The proposed specification uses a ten-minute timeout and two consecutive stale checks.

**Expected result:**

- Running changes to stalled.
- A missing-update alert appears.
- Subsequent stale checks do not create duplicate alerts.
- The fresh update changes the state back to running.
- The existing alert receives a resolution timestamp.
- The same alert ID is retained.

**Evidence to capture:**

- e03_running.png
- e03_stalled.png
- e03_recovered.png

**Status:** PENDING.

### E2E-04 — Duplicate and Out-of-Order Events

**Objective:** Demonstrate consistent history and current-state handling.

**Input:**

1. Select a completed execution.
2. Record its history count, latest event ID and current state.
3. Upload an identical copy of an existing event with the same event ID.
4. Upload a distinct event with a new event ID and an older reported timestamp.

**Expected result:**

- The identical retry creates no additional history entry.
- The retry does not change analytics.
- The distinct older event appears in chronological order.
- The current execution state remains unchanged.
- The latest applicable event ID does not regress.

**Evidence to capture:**

- e04_before.png
- e04_duplicate.png
- e04_older_event.png

**Status:** PENDING.

### E2E-05 — Malformed JSON

**Objective:** Demonstrate rejection of invalid station uploads.

**Input:**

1. Record the current valid execution state and history.
2. Upload an intentionally malformed JSON file through the ingestion pipeline.
3. Inspect the resulting dashboard state and ingestion logs.

**Expected result:**

- No accepted event is created.
- The dashboard retains its last valid execution state.
- Existing history remains unchanged.
- Person 1 demonstrates the corresponding ingestion rejection.

An invalid station upload does not necessarily make the REST API unavailable. An API outage warning is not expected solely because malformed JSON was uploaded.

**Evidence to capture:**

- e05_before.png
- e05_after.png
- e05_ingestion_rejection.png

**Status:** PENDING.

## 12. Integrated Evidence Record

Store final AWS-connected demonstration evidence under:

output/screenshots/live/

For each scenario, record the actual upload identifiers, timestamps, observed results and supporting screenshots.

| Scenario | Actual result | Status |
| --- | --- | --- |
| E2E-01 Normal execution | Not executed | Pending |
| E2E-02 Failure and alert | Not executed | Pending |
| E2E-03 Stall and recovery | Not executed | Pending |
| E2E-04 Duplicate and older events | Not executed | Pending |
| E2E-05 Malformed JSON | Not executed | Pending |

Update test_results.md after executing these scenarios.

Do not mark a scenario as passed until its expected behavior and supporting evidence have been verified.

Review screenshots and terminal logs for personal information and credentials before publishing.

## 13. Suggested Presentation Narration

### Introduction

My contribution to Project Cheesecake is the React dashboard for the Enterprise Test Operations and Monitoring Platform.

The dashboard provides test engineers with a centralized interface for monitoring executions, investigating failures, inspecting event histories and reviewing alerts and operational analytics.

### Dashboard Overview

The dashboard retrieves information from four REST API endpoints and automatically refreshes its data with a configurable polling interval.

The overview summarizes pass rate, average execution duration, average upload delay and active incidents.

Engineers can search for individual executions and filter them by queued, running, passed, failed or stalled states.

### Run History and Alerts

Selecting an execution displays its chronological event history, reported progress, latest step and any recorded error codes.

The alerts panel distinguishes active and resolved incidents and provides opening and resolution timestamps.

The monitoring service calculates the current execution state, while the frontend presents the returned information.

### Reliability

The dashboard handles unavailable metrics, empty responses and API failures.

If the backend becomes temporarily unavailable, the frontend preserves the last successfully retrieved information and displays a visible warning.

When the backend becomes available again, polling resumes and the dashboard automatically recovers.

### Integration and Testing

The dashboard was successfully integrated with the FastAPI backend using local synthetic data.

All four endpoints returned HTTP 200 OK. Local integration passed eight verification checks, including actual backend outage handling and automatic recovery.

All six automated frontend tests passed, and the production build completed successfully.

### Integrated Demonstration

During the final demonstration, show the observed results of the five integrated scenarios described in Section 11.

Describe AWS-connected behavior as verified only after the scenarios have actually been executed.

## 14. Final Demonstration Checklist

- [x] React dashboard implemented.
- [x] Mock scenarios verified.
- [x] Search and state filters verified.
- [x] Alert filtering verified.
- [x] Automated logic tests passed.
- [x] Production build successful.
- [x] Local FastAPI integration completed.
- [x] Four API endpoints verified.
- [x] Automatic polling verified.
- [x] Actual API outage tested.
- [x] Automatic recovery tested.
- [x] Alert identifier wrapping implemented.
- [x] Local integration screenshots collected.
- [x] Final branch regression tests.
- [x] Related Alerts wrapping visually confirmed.
- [ ] AWS-connected API verified.
- [ ] Backend record consistency verified.
- [ ] Normal execution scenario verified.
- [ ] Failure scenario verified.
- [ ] Stall and recovery scenario verified.
- [ ] Duplicate and older event scenario verified.
- [ ] Malformed JSON scenario verified.
- [ ] Final integrated screenshots collected.
- [ ] Final demonstration recorded.

## 15. Conclusion

The TestOps dashboard has successfully completed independent frontend development, mock verification, automated testing, production compilation and local FastAPI integration.

The remaining work consists of coordinated end-to-end testing against the AWS-connected platform.

The local integration screenshots and testing report provide documented evidence of completed frontend and API connectivity verification.
