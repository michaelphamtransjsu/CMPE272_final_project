# TestOps — Project Cheesecake

**CMPE 272: Enterprise Software | Enterprise Test Operations & Monitoring Platform**  
**Component:** Person 4 — Dashboard and End-to-End Demonstration

TestOps is a React dashboard that provides test engineers with a centralized view of test execution health, event history, operational alerts and performance metrics. It consumes REST API responses from the backend and supports independent development using synthetic JSON fixtures.

## Project status

| Milestone | Status |
| --- | --- |
| React dashboard and mock data | Complete |
| Manual frontend verification | 7/7 passed |
| Automated logic and fixture tests | 6/6 passed |
| Production build | Successful |
| REST API client implementation | Complete; live compatibility not yet verified |
| Live backend integration | Pending Person 3 API handoff |
| Integrated end-to-end demonstration | Pending team integration |

Local verification was completed on macOS on November 30, 2026. All local results use synthetic data; they do not establish live backend or AWS operation.

## Technology stack

- React 18 and Vite 6
- JavaScript, CSS and Fetch API
- Node.js built-in test runner
- JSON fixtures for local development

## Getting started

Prerequisites: Node.js 20 or later (22 recommended) and npm.

From the repository root:

```bash
cd dashboard
npm ci
npm run dev
```

If a lockfile is not yet present, run `npm install` instead of `npm ci`. Open the local URL printed by Vite (typically `http://127.0.0.1:5173`). No `.env` file or AWS credentials are required for mock mode.

## Features

- **Test monitoring:** queued, running, passed, failed and stalled states; searchable and filterable run table; state distribution.
- **Run history:** chronological events, latest step, environment, progress, event IDs, UTC timestamps and error codes.
- **Alert management:** active and resolved incidents, opening and resolution timestamps, related run selection and filtering.
- **Analytics:** backend-calculated pass rate, average duration, average upload delay and failure counts by error code.
- **Automatic refresh:** polls runs, alerts, metrics and selected history with a configurable delay (five seconds by default); supports manual refresh and displays the last successful runs refresh.
- **Resilience:** handles empty responses, null numeric metrics and failed requests; retains the last successful data per endpoint and displays visible errors without silently switching to mock data.

In mock mode, the scenario selector supports Standard / failed run, Empty data and API unavailable.

## API contract

The client implements the latest proposed team contract. Final response compatibility and authentication requirements must be confirmed with the backend owner.

| Method and endpoint | Expected response |
| --- | --- |
| `GET /runs` | `runs` array: `run_id`, `unit_id`, `state`, `step`, `last_reported_at`, `last_received_at`, `last_event_id` |
| `GET /runs/{run_id}/history` | `events` array: `event_id`, `reported_at`, `reported_status`, `step`, `progress_pct`, `error_code`, and `received_at` / `environment` when available |
| `GET /alerts` | `alerts` array: `alert_id`, `run_id`, `reason`, `opened_at`, `resolved_at` |
| `GET /metrics` | Object: `pass_rate_pct`, `average_duration_seconds`, `average_upload_delay_seconds`, `failure_counts_by_code` |

## Live API configuration

Once Person 3 provides the API root, create a local environment file inside `dashboard/`:

```bash
cp .env.example .env
```

Example configuration for a local backend:

```dotenv
VITE_API_BASE_URL=http://127.0.0.1:8000
VITE_REFRESH_MS=5000
```

Replace the example URL with the actual API root (without `/runs`), then restart Vite. The header will display `LIVE API`; successful requests must be verified separately. The backend must permit CORS from the dashboard's actual origin. Authentication is not implemented because it was not specified in the proposed contract. Vite environment values are public; do not store credentials or tokens in them. Use HTTPS for an HTTPS-hosted dashboard. To return to mock mode, clear `VITE_API_BASE_URL` and restart Vite.

## Testing and production build

From `dashboard/`:

```bash
npm test
npm run build
npm run preview
```

The automated suite tests data handling and mock fixtures, not browser automation. The shared CI test command from the repository root is `cd dashboard && npm test`; dependency installation (`npm ci`) is required before production compilation.

| Verification | Result |
| --- | --- |
| Failed run inspection | Pass |
| Empty data handling | Pass |
| Simulated API outage | Pass |
| Mock recovery and automatic refresh | Pass |
| Search | Pass |
| All five state filters | Pass |
| Active/resolved alert filtering | Pass |
| Automated tests | 6 passed, 0 failed |
| Vite production build | Successful |

See [verification report](output/test_results.md), [screenshots](output/screenshots/) and [demo walkthrough](output/demo_walkthrough.md) for supporting evidence.

## Integrated demonstration plan

The following scenarios remain pending until the ingestion, monitoring and REST API components are integrated:

1. Normal execution: queued → running → passed, with three chronological events.
2. Failed execution: failed step, error code and failure alert.
3. Stalled execution and recovery: stalled state, missing-update alert and subsequent alert resolution.
4. Duplicate and out-of-order events: no duplicate history entry or incorrect current-state regression.
5. Malformed JSON: last valid state remains unchanged and ingestion rejection is verified by the ingestion owner.

## Project structure

```text
dashboard/
├── input/                 # Synthetic API responses
│   └── histories/         # Per-run history fixtures
├── src/
│   ├── main.jsx           # Dashboard components and polling
│   ├── api.js             # Mock/live API client
│   ├── model.js           # Validation and display helpers
│   └── style.css          # Dashboard styling
├── tests/                 # Automated logic tests
├── output/
│   ├── screenshots/      # Local verification evidence
│   ├── test_results.md
│   └── demo_walkthrough.md
├── .env.example
├── package.json
├── index.html
└── README.md
```

Commit `package-lock.json` from the local installation. Do not commit `node_modules/`, `dist/`, `.env`, `.env.local` or `.DS_Store`.

## Component ownership

Person 4 owns the React dashboard, REST API consumption, polling, frontend verification and coordination of the integrated demonstration. Status-file validation, event storage, monitoring rules, incident generation, backend metric calculations and shared CI/CD are owned by the other project components. All bundled test data is fictional.
