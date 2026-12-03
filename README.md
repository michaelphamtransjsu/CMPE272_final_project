# CMPE 272 Enterprise Test Operations & Monitoring Platform

[Final project report (Word)](project_information/CMPE272_Final_Report.docx)

## Deploy the platform

AWS hosts the ingestion Lambda, DynamoDB tables, monitoring Lambdas, and the
one-minute EventBridge schedule. FastAPI and the React dashboard run locally in WSL.
FastAPI reads the live AWS tables with the `cmpe272` profile.

### One-time setup

Use Python 3.12, Node.js 20 or newer, npm, and AWS CLI v2 in WSL. From the repository
root, verify that the first command prints `215038508059`, then install the local
dependencies.

```bash
aws --profile cmpe272 --region us-west-1 sts get-caller-identity --query Account --output text
python3 -m venv .venv
.venv/bin/python -m pip --disable-pip-version-check install -r api/requirements.txt
npm --prefix dashboard ci --no-audit --no-fund
```

The team environment needs Person 1's ingestion bucket, active
`cmpe272-ingestion` Lambda, and the `test_events`, `current_runs`, and `alerts`
tables. The live `current_runs` key is `(unit_id, run_id)`. Deployment uses the
approved `cmpe272-monitoring-stream-role`, `cmpe272-monitoring-stale-role`, and
`cmpe272-monitoring-scheduler-role`. Role setup and permissions are described in
the [monitoring guide](monitoring/README.md#aws-deployment).

### Deploy from the repository root

```bash
.venv/bin/python -B -m scripts.deploy
```

The command verifies the account and live keys, then creates or updates the
monitoring Lambdas and their triggers as needed. It reuses the team ingestion
services and existing healthy monitoring resources. A successful run shows
both functions as `Active`, an enabled `test_events` mapping with
`ReportBatchItemFailures`, and an `ENABLED` schedule at `rate(1 minute)` with the
stale handler configured for 600 seconds. For an AWS authorization error, share
the action and resource in the error with Person 1.

## Start a demo

From the repository root after setup and deployment, run this in an interactive
WSL terminal.

```bash
.venv/bin/python -B -m scripts.demo
```

Keep that terminal open. Open [the dashboard](http://127.0.0.1:5173/) and look
for **LIVE API**. [FastAPI docs](http://127.0.0.1:8000/docs) are also available.
Choose `quick` or `stall` in the terminal. Each selection prints a fresh
`CT-DEMO-…` unit and `RUN-DEMO-…` attempt and uploads a status file to Person 1's
S3 `incoming/` prefix. The terminal confirms each state in DynamoDB and the API.

On the dashboard, click **Test runs**, enter the printed unit ID in **Search runs**,
and click the unit button on the row with the printed run ID. Check **Run timeline**
for the event and **Alerts & incidents** for the alert ID printed by the terminal.
Use **Refresh** to refresh the list immediately.

### Quick presentation

1. Choose `quick` and show the **Running** attempt.
2. Press Enter in the terminal to report a failure. Show **Failed**, the
   `MEM_TIMEOUT` event, and its active **test failed** alert.
3. Press Enter to start the `-RETEST` attempt for the same unit. Show both rows.
   The original is **Failed** and the new attempt is **Running**.
4. Press Enter again to mark the retest **Passed** and return to the demo menu.

### Stall and recovery

1. Choose `stall` and show the **Running** attempt. Keep the terminal open while
   the unit stays silent for the live 600-second timeout and the next scheduled
   check.
2. When the terminal reports an active `missing_update` alert, show the **Stalled**
   row and its matching **missing update** alert.
3. Press Enter to send a fresh update. The row returns to **Running**, and the
   same alert ID shows **Resolved** with its original opening time.
4. Press Enter again to mark the demo attempt **Passed** and return to the menu.

For an instant local illustration, replay the existing fixture's simulated
clock checks from the repository root. Compare the `RUN-1044` and
`missing_update` records in the two generated snapshots.

```bash
python3 -B -m monitoring --timeout-seconds 600
cat monitoring/output/during_stall/{current_runs,alerts}.json
cat monitoring/output/{current_runs,alerts}.json
```

Choose `quit` at the menu or press **Ctrl+C** in the demo terminal to stop the
local API and dashboard. The shared AWS ingestion, monitoring, and schedule
continue running.

### Component branches

`main` contains the runnable [ingestion](ingestion/README.md),
[monitoring](monitoring/README.md), [API](api/README.md), and
[dashboard](dashboard/README.md) code. `origin/person1-ingestion` contains Person 1's
updated schema setup for the live `unit_id` key. The deploy command validates
the deployed schema and uses Person 1's existing infrastructure.
Person 4's `person4-final` update is in `origin/main` through PR #3. It includes
alert text wrapping, updated screenshots, and the expanded
[dashboard walkthrough](dashboard/output/demo_walkthrough.md).

## Final Demo Video

[Watch the Project Cheesecake End-to-End Demonstration](https://youtu.be/QTCcUyN4e0k)
