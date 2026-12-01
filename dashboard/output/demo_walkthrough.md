# TestOps — Dashboard and End-to-End Demo Walkthrough

**Project Cheesecake | CMPE 272 — Enterprise Software**  
**Component:** Person 4 — React Dashboard and End-to-End Demonstration  
**Local verification:** November 30, 2026

## 1. Demo objective

Demonstrate how a test engineer can monitor executions, identify a troubled run, inspect its chronological event history, understand failure or stall alerts, and review operational analytics from a centralized dashboard.

The application consumes four REST API endpoints: `GET /runs`, `GET /runs/{run_id}/history`, `GET /alerts`, and `GET /metrics`. The dashboard polls the backend and displays the latest successfully received data. Ingestion, validation, monitoring decisions and metric calculations are handled by the other project components.

| Demonstration stage | Status |
| --- | --- |
| Local dashboard with synthetic API responses | Verified |
| Manual frontend checks | 7/7 passed |
| Automated logic and fixture tests | 6/6 passed |
| Production compilation | Successful |
| Live API connectivity | Pending backend handoff |
| Five integrated upload scenarios | Pending team integration |

All bundled data and demo units are fictional. The local demonstration is evidence of frontend functionality, not evidence of successful S3 ingestion, Lambda processing or live backend operation.

## 2. Launch the dashboard locally

From the repository root, with Node.js 20+ and npm installed:

```bash
cd dashboard
npm ci
npm run dev
```

Use `npm install` instead of `npm ci` if a lockfile is not present. Open the URL printed by Vite (normally `http://127.0.0.1:5173`). Leave the terminal running. Ensure `VITE_API_BASE_URL` is unset or blank and the header displays **LOCAL MOCK**. No AWS credentials are required.

Before starting, select **Standard / failed run**, clear the search field, choose **All states** and **All alerts**, and wait for the first successful refresh.

## 3. Local demonstration — verified results

Suggested presentation order: overview → failed run → stalled run and alerts → filters → empty data → outage and recovery → test results. The following steps can be repeated with the bundled fixtures.

### 3.1 Operations overview

Show the top of the dashboard and explain that each row represents one test execution, not one physical unit or one status-file upload.

| Dashboard indicator | Standard mock value |
| --- | ---: |
| Total executions | 8 |
| Queued / Running / Passed / Failed / Stalled | 1 / 2 / 3 / 1 / 1 |
| Pass rate | 75% |
| Average duration | 7m 45s |
| Average upload delay | 3s |
| Active alerts / total incidents | 2 / 3 |
| Failure counts by code | MEM_TIMEOUT: 1 |

Explain that pass rate uses completed runs only (three passed and one failed); duration and upload delay are returned by the analytics API. The dashboard derives state and alert counts from the returned lists. Point out the UTC last successful runs refresh timestamp and configured five-second polling delay.

Evidence: [Overview](screenshots/00_dashboard_overview.png) · [Timeline and alerts](screenshots/00_dashboard_timeline_alerts.png).

### 3.2 Inspect a failed execution (M01)

1. In **Current test runs**, select `CT-010 / RUN-1045`.
2. Scroll to **Run timeline** and inspect its three events: queued, running and failed.
3. Show the latest step (`memory_check`, displayed as “memory check”), environment (`lab-a`), last progress (40%), UTC reported/received timestamps and `MEM_TIMEOUT` error code.
4. Point out the related active failure alert `ALT-002`.

**Observed:** Correct run selection, chronological history, error code and related alert were visible. **PASS.**

Evidence: [Failed run inspection](screenshots/01_failed_run.png).

### 3.3 Inspect a stalled run and filter alerts (M07)

1. Select `CT-007 / RUN-1042`. Show its stalled current state, latest running station event (`EVT-002`) at 40% progress, and missing-update alert `ALT-001`.
2. Explain that stalled is inferred by the monitoring service; it is not a station-reported status. The timeline therefore correctly retains the last reported running event.
3. In **Alerts & incidents**, choose **All alerts** (3), **Active** (2), and **Resolved** (1).
4. Inspect `ALT-003` for `RUN-1047`, which shows both its opening and resolution timestamps. Restore **All alerts**.

**Observed:** All three filters returned the expected incidents; active and resolved statuses and timestamps were visible. **PASS.** The fixtures demonstrate already-stored alert states, not live alert creation or resolution.

Evidence: [Stalled run](screenshots/00_dashboard_timeline_alerts.png) · [All alerts](screenshots/14_alerts_all.png) · [Active](screenshots/15_alerts_active.png) · [Resolved](screenshots/16_alerts_resolved.png).

### 3.4 Search and state filters (M05–M06)

Enter `CT-010` in the search box: only `RUN-1045` should remain. Enter `XY-999`: the table should show “No matching runs” and 0 of 8 executions. Clear the search field.

Select each state in the **All states** dropdown. Verify the following counts and then restore **All states**.

| Filter | Expected and observed | Evidence |
| --- | ---: | --- |
| Queued | 1 | [Screenshot](screenshots/09_filter_queued.png) |
| Running | 2 | [Screenshot](screenshots/10_filter_running.png) |
| Passed | 3 | [Screenshot](screenshots/11_filter_passed.png) |
| Failed | 1 | [Screenshot](screenshots/12_filter_failed.png) |
| Stalled | 1 | [Screenshot](screenshots/13_filter_stalled.png) |

**Observed:** Search, no-match handling, execution counter and all five filters behaved as expected. **PASS (M05 and M06).**

Evidence: [Matching search](screenshots/07_search_match.png) · [No matching runs](screenshots/08_search_no_match.png).

### 3.5 Empty data and unavailable metrics (M02)

Select **Empty data** from the mock scenario dropdown. Verify that all state counts are zero, the runs table is empty, no run remains selected, alerts are empty, no failure codes are shown and numeric metrics display **Unavailable** rather than fabricated zero averages or rates.

**Observed:** All empty and null-value states rendered without a visible crash. **PASS.**

Evidence: [Empty data](screenshots/02_empty_data.png).

### 3.6 Simulated API outage and recovery (M03–M04)

1. Return to **Standard / failed run** and wait for all eight runs to appear. Select a run with loaded history (e.g. `RUN-1042`).
2. Note the last successful runs refresh time. Switch to **API unavailable** without reloading the page.
3. Verify that the overview and selected history display API errors while the last successful runs, metrics, alerts and selected history remain available. Check that the last successful refresh timestamp does not advance during the outage.
4. Return to **Standard / failed run**. Confirm the warning clears. Observe the refresh timestamp again after approximately ten seconds without pressing Refresh.

**Observed:** Outage warnings appeared and previous data was retained. After recovery, the refresh timestamp advanced from `20:24:20 UTC` to `20:24:40 UTC`. **PASS (M03 and M04).** The screenshot pair establishes advancing timestamps, not an independent measurement of every five-second interval. Preservation of the last successful timestamp is also covered by an automated logic test.

Evidence: [Outage overview](screenshots/03_api_outage_overview.png) · [Outage history](screenshots/04_api_outage_history.png) · [Refresh before](screenshots/05_refresh_before.png) · [Refresh after](screenshots/06_refresh_after.png).

### 3.7 Automated tests and build

Open a second terminal in `dashboard/` and execute:

```bash
npm test
npm run build
```

The Node test suite checks empty/null data, fixture coverage and unique run IDs, chronological failed-run history, snapshot preservation during an outage, rejection of invalid API envelopes and consistency of fixture metrics. It is a logic/fixture suite, not automated browser testing.

**Verified on macOS:** 6 tests passed, 0 failed; production build completed in 266 ms using Vite 6.4.6 (34 modules transformed). The generated `dist/` folder is build output, not proof of deployment. Optionally run `npm run preview` to serve the production build locally.

Evidence: [Automated tests](screenshots/17_automated_tests.png) · [Production build](screenshots/18_production_build.png). Full results: [test_results.md](test_results.md).

## 4. Integrated demo preparation — pending

Before demonstrating actual uploads, coordinate the following handoff:

| Owner | Required preparation |
| --- | --- |
| Person 1 — Ingestion | Provide the actual generator/upload command, configured upload destination and access to acceptance/rejection logs. |
| Person 2 — Monitoring | Confirm stall timeout, required consecutive stale checks, check frequency and alert-resolution behavior. |
| Person 3 — API | Provide the actual API root, confirm response fields, browser CORS and any authentication requirements. |
| Person 4 — Dashboard | Configure live mode, verify all four endpoints, coordinate scenarios and capture observed dashboard evidence. |

Inside `dashboard/`, create `.env` from the example if it does not already exist:

```bash
cp .env.example .env
```

Set `VITE_API_BASE_URL` to the actual API root supplied by Person 3 (not an endpoint such as `/runs`) and `VITE_REFRESH_MS=5000`. Restart Vite. Confirm the header displays **LIVE API**, the mock scenario selector disappears, and actual data or valid empty responses are received without errors. Select an available run to verify history. Use the browser's Network panel to check all four routes and successful responses. LIVE API is a configuration label, not proof of connectivity by itself.

Do not store secrets in Vite environment variables. If requests fail, check the API root, route, response shape, CORS, authentication and HTTP/HTTPS compatibility with Person 3. See [README](../README.md) for configuration details.

### Demo input convention

Use fresh, unique run and event IDs for each rehearsal. The table below uses illustrative labels `RUN-DEMO-01` through `RUN-DEMO-03`; replace them if the ingestion generator imposes a different ID format. Use UTC report timestamps appropriate to the actual demo time, particularly for stall checks. Person 1 supplies the real upload command; no upload command or deployment URL is assumed here.

Each valid station file follows the current ingestion contract. For example, this is a **template** for a running update; replace the report time and identifiers before uploading:

```json
{
  "event_id": "EVT-DEMO-01-02",
  "run_id": "RUN-DEMO-01",
  "unit_id": "CT-DEMO-01",
  "environment": "lab-a",
  "reported_at": "REPLACE_WITH_CURRENT_UTC_ISO_TIMESTAMP",
  "reported_status": "running",
  "step": "memory_check",
  "progress_pct": 40,
  "error_code": null
}
```

The ingestion service adds `received_at`. Do not upload `stalled` as a station state; it is inferred by monitoring. After each upload, wait for processing and the next successful dashboard poll; do not reload the page to demonstrate automatic updates. Clear filters and select the relevant run. Record actual IDs and timestamps.

## 5. Mandatory integrated scenarios — all pending

### E01 — Normal execution

- **Input:** Person 1 uploads three events for one new run: queued (`boot_check`, 0%), running (`memory_check`, 40%), then passed (`final_check`, 100%). Use distinct event IDs and increasing report timestamps. Keep the run ID and unit ID unchanged.
- **Expected:** One row progresses queued → running → passed; the selected timeline retains exactly three updates in report-time order. The final progress is 100%.
- **Evidence to capture:** `screenshots/live/e01_queued.png`, `e01_running.png`, `e01_passed.png` (show current row and timeline at each stage).

### E02 — Failed execution

- **Input:** For a different new run, upload a running update followed by a failed update at `memory_check`, progress 40%, error code `MEM_TIMEOUT`, using distinct IDs.
- **Expected:** Failed state, failed step and error code visible in history; exactly one failure alert for that incident. The failure analytics includes the corresponding code. If other runs already exist, compare metric changes against baseline instead of assuming an absolute count or pass rate.
- **Evidence to capture:** `screenshots/live/e02_failed_run.png` and `e02_failure_alert.png`.

### E03 — Stalled execution and recovery

- **Input:** Upload a running update for a third new run. Stop updates until Person 2's configured stall checks fire. The proposed configuration is a ten-minute timeout and two consecutive stale checks; confirm actual deployed settings. If necessary, agree on a shorter demo configuration with Person 2 and document it. Upload a fresh running update with a new event ID and later report timestamp after a stall is detected.
- **Expected:** Running → stalled → running. A missing-update alert opens; subsequent checks do not create duplicate alerts for the same incident. The fresh update resolves the same alert ID and populates its resolution timestamp. The history retains station-reported running events rather than inventing a stalled station event.
- **Evidence to capture:** `screenshots/live/e03_running.png`, `e03_stalled.png`, `e03_recovered.png` (include alert ID and resolution timestamp).

### E04 — Duplicate and out-of-order updates

- **Input:** Reuse the completed run from E01. Record its current state, latest event ID and history count. Upload an identical copy of the passed event with the same event ID and content. Then upload a distinct running event with a new event ID but a report timestamp between the original queued and running events (same run and unit).
- **Expected:** The identical retry adds no history entry and leaves the current state unchanged. The older distinct event increases history by one and appears in chronological order; the current state remains passed and the latest event ID does not regress. A retry alone must not change analytics.
- **Evidence to capture:** `screenshots/live/e04_before.png`, `e04_duplicate.png`, `e04_older_event.png` (include history and current row).

### E05 — Malformed JSON rejection

- **Input:** Record the latest valid run state and history count. Person 1 uploads a deliberately malformed JSON file (for example, an incomplete JSON object) through the normal upload path.
- **Expected:** No accepted event is created for the malformed file. The dashboard retains its last valid run state and history; Person 1 demonstrates the corresponding rejection in the ingestion log. A malformed station upload does not necessarily mean the REST API is unavailable, so an API outage banner is not expected solely from this input.
- **Evidence to capture:** `screenshots/live/e05_before.png`, `e05_after.png`, `e05_ingestion_rejection.png` (or equivalent sanitized log evidence).

## 6. Integrated evidence record

Create `output/screenshots/live/` when running the integrated demo. Use the filenames listed above (all names within a scenario refer to that same folder). For each scenario, record the actual upload identifiers, timestamp, expected and observed result, pass/fail status, and evidence path in [test_results.md](test_results.md). Include the actual stall settings and any backend compatibility changes. Review screenshots and logs for credentials or personal identifiers before committing.

| ID | Scenario | Actual IDs / observed result | Status |
| --- | --- | --- | --- |
| E01 | Normal progression | Not executed | Pending |
| E02 | Failure and alert | Not executed | Pending |
| E03 | Stall and recovery | Not executed | Pending |
| E04 | Duplicate and older event | Not executed | Pending |
| E05 | Malformed JSON | Not executed | Pending |

Do not mark a scenario as passed until its upload, screen change and required supporting evidence have been verified. If a check fails, retain the evidence, document the discrepancy and rerun after the responsible component owner fixes it.

## 7. Suggested presentation narration

> My contribution is the React dashboard for the Enterprise Test Operations and Monitoring Platform. It gives test engineers a centralized view of current executions, chronological event history, operational alerts and performance analytics. The frontend consumes four REST endpoints and automatically refreshes data with a configurable polling delay, while displaying the last successful refresh so users can recognize stale information.
>
> Here we can inspect a failed execution, identify the failed step and reported error code, and link it to an active alert. A stalled execution is different: the station's last reported event may still be running, while the monitoring service identifies the missing update. The dashboard also distinguishes active and resolved incidents and displays backend-calculated analytics.
>
> For resilience, the frontend handles empty responses and unavailable metrics. During a simulated API outage, it retains the last successfully received data and clearly displays an error rather than presenting stale data as fresh. Local verification passed all seven manual checks, six automated logic tests, and the production build.

For the final live presentation, follow Section 5 and describe each scenario's actual observed result. Until integration is complete, describe those scenarios as planned, not demonstrated. If live services fail during a presentation, disclose the failure and use local mock mode as a clearly labeled frontend demonstration rather than presenting fixtures as live data.
