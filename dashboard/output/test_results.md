
# TestOps — Testing and Verification Report

**Project:** Project Cheesecake  
**Course:** CMPE 272 — Enterprise Software  
**Component:** Person 4 — Dashboard and End-to-End Demonstration  
**Last updated:** December 1, 2026

## 1. Testing Summary

| Testing category | Result |
| --- | --- |
| Manual mock verification | 7/7 passed |
| Automated frontend tests | 6/6 passed |
| Local API endpoint verification | 4/4 passed |
| Local API integration checks | 8/8 passed |
| Alert identifier wrapping | Passed in alerts panel |
| Regression testing | 6/6 passed |
| Production build | Successful |
| AWS-connected verification | Pending |
| Integrated end-to-end scenarios | Pending |

## 2. Testing Environment

- Operating system: macOS
- Frontend: React 18 and Vite 6
- Backend: FastAPI and Uvicorn
- Python: 3.14.7
- Browser: Google Chrome
- Frontend URL: http://localhost:5173
- Backend URL: http://127.0.0.1:8000
- Backend data source: Local synthetic JSON
- Automatic refresh interval: 5 seconds

## 3. Manual Mock Verification

Testing performed on November 30, 2026.

| ID | Test case | Expected result | Result |
| --- | --- | --- | --- |
| MT-01 | Failed run inspection | Display chronological events, failure code and related alert | PASS |
| MT-02 | Empty data | Display empty lists and unavailable metrics | PASS |
| MT-03 | Simulated API outage | Display warning and retain last successful data | PASS |
| MT-04 | Automatic refresh and mock recovery | Refresh timestamp advances and warning clears | PASS |
| MT-05 | Search functionality | Matching and non-matching searches display correctly | PASS |
| MT-06 | State filtering | Correctly filter all five test states | PASS |
| MT-07 | Alert filtering | Display active and resolved alerts correctly | PASS |

### Mock Testing Evidence

- [Failed run](screenshots/01_failed_run.png)
- [Empty data](screenshots/02_empty_data.png)
- [API outage overview](screenshots/03_api_outage_overview.png)
- [API outage history](screenshots/04_api_outage_history.png)
- [Refresh before](screenshots/05_refresh_before.png)
- [Refresh after](screenshots/06_refresh_after.png)
- [Search match](screenshots/07_search_match.png)
- [Search no match](screenshots/08_search_no_match.png)
- [Queued filter](screenshots/testing%20queued.png)
- [Running filter](screenshots/testing%20running.png)
- [Passed filter](screenshots/testing%20passed.png)
- [Failed filter](screenshots/testing%20failed.png)
- [Stalled filter](screenshots/testing%20stalled.png)
- [Alert filtering](screenshots/Alert%20filtering.png)

## 4. Automated Frontend Testing

Execution command:

```bash
npm test
```

| ID | Test case | Result |
| --- | --- | --- |
| UT-01 | Empty lists and null analytics render as unavailable | PASS |
| UT-02 | Mock data covers all five states and run IDs are unique | PASS |
| UT-03 | Selected failed run has chronological events, error code and active alert | PASS |
| UT-04 | API outage preserves the last successful snapshot and timestamp | PASS |
| UT-05 | Invalid API response envelopes are rejected | PASS |
| UT-06 | Mock metrics agree with accepted event history | PASS |

These tests verify frontend data handling and mock fixtures using the Node.js built-in test runner. They are not automated browser tests.

## 5. Local FastAPI Integration

Testing performed on December 1, 2026.

The React dashboard was connected to Person 3's FastAPI implementation using the local backend data source.

Backend launch command:

```bash
DATA_SOURCE=local uvicorn main:app --reload
```

Frontend environment configuration:

```dotenv
VITE_API_BASE_URL=http://127.0.0.1:8000
VITE_REFRESH_MS=5000
```

The dashboard successfully switched from LOCAL MOCK to LIVE API mode. No frontend API client changes were required.

### 5.1 Endpoint Verification

| Endpoint | HTTP result | Dashboard behavior |
| --- | --- | --- |
| GET /runs | 200 OK | Current test executions displayed |
| GET /runs/{run_id}/history | 200 OK | Selected run history displayed |
| GET /alerts | 200 OK | Active and resolved alerts displayed |
| GET /metrics | 200 OK | Aggregate analytics displayed |

**Result: 4/4 endpoints verified.**

### 5.2 Integration Checks

| ID | Test case | Observed result | Status |
| --- | --- | --- | --- |
| IT-01 | FastAPI startup | Backend started successfully | PASS |
| IT-02 | Frontend-backend connection | Dashboard entered LIVE API mode and received data | PASS |
| IT-03 | API endpoint connectivity | All four endpoints returned HTTP 200 | PASS |
| IT-04 | CORS compatibility | Browser successfully accessed backend responses | PASS |
| IT-05 | Automatic polling | Repeated successful HTTP requests observed | PASS |
| IT-06 | Backend response rendering | Runs, history, alerts and metrics displayed | PASS |
| IT-07 | Actual backend outage | Warning displayed and previous data retained | PASS |
| IT-08 | Automatic recovery | Warning cleared and refresh timestamp advanced after backend restart | PASS |

**Result: 8/8 local integration checks passed.**

These checks establish local HTTP connectivity and frontend behavior, not AWS-connected end-to-end operation.

### 5.3 Observed Backend Data

| Metric | Observed value |
| --- | --- |
| Total current runs | 3 |
| Queued | 0 |
| Running | 1 |
| Passed | 1 |
| Failed | 1 |
| Stalled | 0 |
| Backend-reported pass rate | 40% |
| Backend-reported average duration | 12m 20s |
| Backend-reported average upload delay | 3s |
| Active alerts | 1 |
| Resolved alerts | 1 |
| POWER_FAULT count | 2 |
| CHECKSUM_MISMATCH count | 1 |

These values describe the local integration dataset and are not production measurements.

## 6. Actual API Outage and Recovery

### Test procedure

1. Launch FastAPI and the React dashboard.
2. Confirm successful API responses.
3. Stop the FastAPI process using Ctrl+C.
4. Observe the dashboard during subsequent polling.
5. Verify that the previous successful data remains visible.
6. Restart FastAPI.
7. Verify automatic recovery.

### Observed results

- API failure was detected.
- A visible error warning appeared.
- Previously retrieved metrics and run counts remained available.
- Previously retrieved alert counts were preserved.
- The dashboard remained accessible.
- The warning disappeared after backend restart.
- The last successful refresh timestamp advanced.

**Result: PASS**

## 7. CSS Refinement

### Identified issue

Long alert identifiers returned by the backend could overflow their containers at narrower browser widths.

### Implemented fix

- Set the alert grid content column to minmax(0, 1fr).
- Set min-width to 0 on alert content containers.
- Apply overflow-wrap: anywhere to alert content and related alerts.

### Verification

Long alert identifiers were visually confirmed to wrap correctly inside the Alerts & Incidents panel. Existing alert information and run history remained visible.

The Related Alerts container was visually verified on the final branch. Long identifiers wrap correctly.

## 8. Regression Testing and Production Build

After implementing the CSS refinement, the following commands were executed in the integration copy:

```bash
npm test
npm run build
```

### Automated regression results

| Metric | Result |
| --- | --- |
| Total tests | 6 |
| Passed | 6 |
| Failed | 0 |
| Skipped | 0 |
| Cancelled | 0 |

### Production build results

| Metric | Result |
| --- | --- |
| Vite version | 6.4.6 |
| Modules transformed | 34 |
| Build duration | 267 ms |
| Build status | Successful |

The verified CSS refinement was subsequently transferred to the person4-final branch. Final branch verification passed: 6/6 tests, zero failures, and a successful production build in 389 ms. All 51 previously checked screenshot references were valid.

## 9. Local API Integration Evidence

| Evidence | Screenshot |
| --- | --- |
| Swagger API documentation | [01_swagger.png](screenshots/local_api/01_swagger.png) |
| API-connected dashboard overview | [02_live_overview.png](screenshots/local_api/02_live_overview.png) |
| Run timeline and alerts | [03_live_details.png](screenshots/local_api/03_live_details.png) |
| Failure history and error code | [04_failure_history.png](screenshots/local_api/04_failure_history.png) |
| Successful HTTP requests | [05_http_verification.png](screenshots/local_api/05_http_verification.png) |
| Actual backend outage | [06_api_outage.png](screenshots/local_api/06_api_outage.png) |
| Automatic recovery overview | [07_recovery_overview.png](screenshots/local_api/07_recovery_overview.png) |
| Automatic recovery history | [08_recovery_history.png](screenshots/local_api/08_recovery_history.png) |
| Alert identifier wrapping | [09_alert_wrapping.png](screenshots/local_api/09_alert_wrapping.png) |
| Automated regression tests | [10_regression_tests.png](screenshots/local_api/10_regression_tests.png) |
| Successful production build | [11_production_build.png](screenshots/local_api/11_production_build.png) |

## 10. Known Data Inconsistencies

During local integration, inconsistencies were observed between the current-run records and event histories.

### RUN-1042

- Current-run state: Failed
- Latest historical event: Running

### RUN-1044

- Current-run state: Running
- Latest historical event: Failed
- Historical error code: CHECKSUM_MISMATCH
- Historical progress: 67%

The monitoring records and ingestion history also contained different timestamps.

The dashboard renders the respective API responses without overriding backend-calculated states. These inconsistencies appear to originate from mismatched local synthetic datasets and require verification against the AWS-connected system.

## 11. Pending End-to-End Verification

| ID | Scenario | Expected result | Status |
| --- | --- | --- | --- |
| E2E-01 | Queued, running and passed events | One run advances through all three states and retains three chronological updates | PENDING |
| E2E-02 | Failed execution | Failed step, error code and one failure alert displayed | PENDING |
| E2E-03 | Stalled execution and recovery | Stalled state appears, then a fresh update resolves the alert | PENDING |
| E2E-04 | Duplicate and older events | No duplicate entry; older event appears chronologically without changing the latest state | PENDING |
| E2E-05 | Malformed JSON | Last valid dashboard state retained; ingestion rejection verified | PENDING |

These scenarios require coordination with the ingestion, monitoring and API component owners.

## 12. Conclusion

The React dashboard has successfully completed independent mock verification, automated logic testing, local FastAPI integration, actual API outage and recovery testing, and production compilation.

All four REST API endpoints were successfully accessed through the frontend. The minor alert identifier overflow issue was addressed and regression tests passed.

Remaining verification consists of AWS-connected API testing, confirmation of consistent backend records, the five integrated end-to-end demonstration scenarios.
