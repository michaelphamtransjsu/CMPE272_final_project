# CMPE 272 final presentation script

**Enterprise Test Operations & Monitoring Platform · Project Cheesecake**

**Course slot and planned total** 15:00, including 3:30 for the live failure-and-retest demo and 1:05 for the local stall replay. All four teammates speak during the presentation. The course’s 15-minute live presentation requirement appears on page 14 of the opening lecture. [CMPE 272 Lecture 01, page 14](</mnt/c/Users/Michael Pham-Tran/Downloads/CSE272_midterm/Lecture-01_CMPE-272_Bond_FA26.pdf>)

**Source revision** `integration/dashboard-demo` at `67a7590f46db765d9c5170648ffb0cc8afaa0890`. The deck’s AWS-backed rehearsal uses `CT-DEMO-43E688F83FE8`, original `RUN-DEMO-43E688F83FE8`, and retest `RUN-DEMO-43E688F83FE8-RETEST`. Its clock replay uses the same serial and the separate `RUN-DEMO-43E688F83FE8-STALL` attempt. On presentation day, use the fresh IDs printed by `quick` and carry that one serial through the live demo and local replay. [Integrated source](https://github.com/michaelphamtransjsu/CMPE272_final_project/tree/67a7590f46db765d9c5170648ffb0cc8afaa0890) · [Verified Word report](CMPE272_Final_Report.docx)

## Timing

| Slide | Title | Speaker | Length | Elapsed |
| --- | --- | --- | --- | --- |
| 01 | “This unit failed and was retested. What happened on each attempt, and does it need attention now?” | Shanila Nehlin · Dashboard and opening | 00:50 | 00:00–00:50 |
| 02 | One unit, two attempts | Shanila Nehlin · Dashboard and workflow | 00:55 | 00:50–01:45 |
| 03 | How a status file reaches the dashboard | Michael Pham-Tran · Monitoring and integration | 01:15 | 01:45–03:00 |
| 04 | One accepted event per key | Anshita Shah · Ingestion | 01:15 | 03:00–04:15 |
| 05 | From station status to run state | Michael Pham-Tran · Monitoring | 01:15 | 04:15–05:30 |
| 06 | The API fields behind the dashboard | Maithili Divecha · API | 01:10 | 05:30–06:40 |
| 07 | Find the unit. Select the attempt. | Shanila Nehlin · Dashboard | 00:55 | 06:40–07:35 |
| 08 | Live demo · Failure and retest | Shanila Nehlin · Browser, with Michael Pham-Tran · Terminal A | 03:30 | 07:35–11:05 |
| 09 | Simulated clock · Stall and recovery | Michael Pham-Tran · Monitoring and Terminal B | 01:05 | 11:05–12:10 |
| 10 | What we verified | Maithili Divecha · API and verification | 01:05 | 12:10–13:15 |
| 11 | Limits before production | Anshita Shah · Ingestion and deployment scope | 01:00 | 13:15–14:15 |
| 12 | Does this unit need attention? | Shanila Nehlin · Dashboard and close | 00:45 | 14:15–15:00 |

## Before the timer

Use two WSL terminals and one browser window. Michael owns **Terminal A** for the AWS-backed launcher and **Terminal B** for the local clock replay. Shanila owns the dashboard browser. Share the deck first and arrange the two live views so that either can be brought forward quickly.

From Terminal A, enter the project root and confirm the audited revision and team AWS profile. The launch requires Python 3.12, Node.js 20 or newer, npm, AWS CLI v2, and the existing team deployment in `us-west-1`. Read the account output offstage and compare it with the team account in the README. [Integrated setup guide](https://github.com/michaelphamtransjsu/CMPE272_final_project/blob/67a7590/README.md)

```bash
cd ~/projects/cmpe272/cmpe272_final_project
git rev-parse --short HEAD
aws --profile cmpe272 --region us-west-1 sts get-caller-identity --query Account --output text
ss -ltnp '( sport = :8000 or sport = :5173 )'
```

On a new workstation, prepare the local dependencies offstage. The live path uses the team’s existing AWS tables and monitoring deployment.

```bash
python3 -m venv .venv
.venv/bin/python -m pip --disable-pip-version-check install -r api/requirements.txt
npm --prefix dashboard ci --no-audit --no-fund
```

Start the launcher in **Terminal A** from the repository root and leave it at the `Choose quick, stall, or quit` prompt until slide 08.

```bash
.venv/bin/python -B -m scripts.demo
```

Open [the dashboard](http://127.0.0.1:5173/) and check for **LIVE API**. The launcher configures FastAPI with `DATA_SOURCE=aws`. The badge itself indicates an HTTP connection. Keep the dashboard browser tab ready. [Local FastAPI docs](http://127.0.0.1:8000/docs)

If either default port belongs to another service, use the tested alternate ports from the isolated rehearsal below. For either launcher, start a fresh unit by typing `quick` when slide 08 begins.

In **Terminal B**, change to the project root and paste the `replay_stall` function in the appendix before the talk. While the live run is in progress, copy the exact two IDs from Terminal A when convenient. Enter the original run ID without the retest suffix.

```bash
cd ~/projects/cmpe272/cmpe272_final_project
read -r -p 'Unit ID from Terminal A: ' DEMO_UNIT
read -r -p 'Original run ID from Terminal A: ' DEMO_RUN
```

## 01 · “This unit failed and was retested. What happened on each attempt, and does it need attention now?”

**Speaker** Shanila Nehlin · Dashboard and opening  
**Time** 00:50 · 00:00–00:50

### Say and do

“This unit failed and was retested. What happened on each attempt, and does it need attention now?”

Imagine an engineer coming onto the line after a shift change. The station has sent a file for each update. One file reports a failure, and another says the unit passed. The engineer needs to know which attempt each report belongs to and whether a failure still needs review. Our team built the Enterprise Test Operations & Monitoring Platform around that investigation. We’ll follow one synthetic unit through the system, then run the workflow live.

**Point at** Pause after the question. Point to the serial shared by the original and retest, then to the two run IDs. Let the audience see that the unit stays the same.

**Handoff** Shanila continues. “First, here is what we need the platform to preserve.”

**Evidence** Verified report §§1, 5.1 and the AWS-backed rehearsal.

## 02 · One unit, two attempts

**Speaker** Shanila Nehlin · Dashboard and workflow  
**Time** 00:55 · 00:50–01:45

### Say and do

The serial number follows the unit through retest. Each execution gets a separate run ID, and each update within it gets an event ID. In our example, the original starts at event one and reports a memory timeout at event two. The retest can also have an event one and an event two. Those event numbers belong to its own attempt.

We wanted the platform to accept a valid update once, keep the history of each execution, and flag failures or silence. That gives the engineer a way to reconstruct what happened from the screen, even after more testing takes place.

**Point at** Trace the shared unit into each branch. Point to the repeated EVT-002 labels and the distinct run IDs above them. Read the three goals across the bottom.

**Handoff** “Michael, show us how those station reports move through the system.”

**Evidence** Verified report §§1, 3 and 5.1. Ingestion keys are in ingestion/lambda_src/ingest_core.py.

## 03 · How a status file reaches the dashboard

**Speaker** Michael Pham-Tran · Monitoring and integration  
**Time** 01:15 · 01:45–03:00

### Say and do

Follow the top path from left to right. A synthetic test station uploads a JSON file to S3. The upload invokes the ingestion function, which validates the file and writes a timestamped event to DynamoDB. An insert on that table gives the stream function the accepted report. It evaluates the relevant attempt and can write both its current state and an alert.

Silence needs a second path. An independent EventBridge schedule invokes the stale-check function once a minute so it can examine attempts even when no file arrives. The local FastAPI service reads history, run state, and alerts from the three AWS tables. The React dashboard calls FastAPI over HTTP. This is the configuration for our live demonstration. We also tested the dashboard with an API backed by local JSON.

**Point at** Follow the arrows from station to test_events, then down through the stream function. Point to the separate EventBridge arrow. Finish in the shaded local application area at FastAPI and React.

**Handoff** “Anshita, what happens to the station file before monitoring gets it?”

**Evidence** Verified report Figure 1 and §3. README.md, ingestion/lambda_src/lambda_function.py, monitoring/aws.py, scripts/demo.py.

## 04 · One accepted event per key

**Speaker** Anshita Shah · Ingestion  
**Time** 01:15 · 03:00–04:15

### Say and do

This is the failure update from our AWS-backed rehearsal. For the station, it is a JSON file reporting a memory timeout at the second test stage. The serial, run ID, and event ID are also in the file name. The upload handler checks required fields, the timestamp, and that the file name matches the payload. When the report is valid, ingestion adds the receipt time and forms a key from the unit, the run, and the event.

A conditional write lets the first valid upload add one history event. If the station repeats an identical payload, the receipt time stays the same and the timeline gains zero rows. A changed payload for that key goes to review. An invalid file produces a rejection record. We replayed this same station payload locally to check those outcomes.

**Point at** Point to unit_sn, run_id, and EVT-002 in the actual station JSON, then to reported_status and MEM_TIMEOUT. Read the local replay outcomes and the count of one stored event.

**Handoff** “Michael, take the accepted failure event from here.”

**Evidence** Verified report §4.1. Ingestion process_upload() plus local replay of the rehearsal payload using InMemoryStore.

## 05 · From station status to run state

**Speaker** Michael Pham-Tran · Monitoring  
**Time** 01:15 · 04:15–05:30

### Say and do

The stream handler gets the accepted insert and looks up the attempt by unit and run. The failure report changes the original from Running to Failed. It opens a test-failed alert with the step and error code. The monitor writes the state and alert together so they agree, and it treats a finished attempt as terminal. A separate run ID is how the retest gets its own state.

Here is the other path. If a running attempt goes 600 seconds without an applicable update, the scheduled check can mark it Stalled and open a missing-update alert. A fresh update can bring that attempt back to Running. Recovery updates the same alert with a resolution time and preserves its ID and opening time. We’ll show that clock behavior after the live retest.

**Point at** Follow Running to Failed. Point to test_failed and the transaction label. Then trace the 600-second silence path and circle back to the retained alert ID and opening time.

**Handoff** “Maithili, show how the dashboard reads each of those records.”

**Evidence** Verified report §§4.2 and 5.2. monitoring/rules.py and monitoring/aws.py.

## 06 · The API fields behind the dashboard

**Speaker** Maithili Divecha · API  
**Time** 01:10 · 05:30–06:40

### Say and do

Here’s the actual AWS-backed response for the original attempt, with the fields relevant to the grid selected. GET runs provides the unit and run IDs for the first column. The state becomes Failed and last event ID becomes the Last event value. When the engineer selects a row, the dashboard requests that run’s history. The events carry the recorded status, step and error code, so the timeline can show the memory timeout for event two.

GET alerts supplies the reason and resolution time. A null resolution time means the incident is active. GET metrics supplies pass rate, duration, upload delay and counts by failure code. Those aggregate tiles summarize the data returned to the dashboard. We’ll use the per-attempt views to answer the question about this unit.

**Point at** Start with the actual GET /runs excerpt. Match state and last_event_id to the table columns, then point to the history, alerts and metrics routes and their fields.

**Handoff** “Shanila, show us those fields in the engineer’s view.”

**Evidence** Verified report §4.3. api/main.py, api/metrics.py, dashboard/src/api.js and filtered rehearsal HTTP readback.

## 07 · Find the unit. Select the attempt.

**Speaker** Shanila Nehlin · Dashboard  
**Time** 00:55 · 06:40–07:35

### Say and do

This is the dashboard after our AWS-backed rehearsal. I opened Test runs and searched by the unit serial. The same serial appears in both results. To select the original, I click the unit button on the row with the original run ID. That loads the attempt’s timeline. Look at the failed event and its MEM_TIMEOUT code, then the Related alerts box below it.

To inspect the retest, I select the row ending in RETEST. Its timeline ends at Passed. The Alerts and incidents panel lets me filter Active or Resolved alerts, and the long alert ID stays readable. With the controls in view, we can now create a fresh unit and do this live.

**Point at** Use the numbered callouts. Point to Search runs, then the two run IDs and their states, then MEM_TIMEOUT and the Active related alert. Identify the screenshot as a rehearsal capture.

**Handoff** “Michael will drive the station launcher in the WSL terminal. I’ll stay in the dashboard browser.”

**Evidence** Rehearsal Chromium screenshots on the final dashboard code. dashboard/src/main.jsx, verified report §§4.4 and 5.1.

## 08 · Live demo · Failure and retest

**Speaker** Shanila Nehlin · Browser, with Michael Pham-Tran · Terminal A  
**Time** 03:30 · 07:35–11:05

### Say and do

**0:00–0:45 · Start the original attempt.** Michael says, “I’m starting quick. It creates a fresh unit and publishes a real update to the team’s AWS backend.” In Terminal A type `quick` and press Enter. Read the printed unit and original run IDs. Wait for the Running confirmation and the first prompt. Shanila says, “I’ll search the dashboard for that unit. Here is the original attempt at event one.”

**0:45–1:35 · Report the failure.** Michael says, “This next station update reports a memory timeout.” Press Enter once in Terminal A. Wait for Failed, the printed `test_failed` alert ID, and the next prompt. Shanila says, “The same run is now Failed. Event two shows MEM_TIMEOUT and the failure alert is active.”

**1:35–2:20 · Start a new attempt.** Michael says, “Now I’ll retest the same unit.” Press Enter once when prompted. Wait for the retest Running and the old run Failed confirmations. Shanila says, “Search still shows the same serial. Read the run ID under it. One is the original failure, and the one ending in RETEST is running separately.”

**2:20–3:05 · Pass the retest.** Press Enter once at the next prompt. Wait for Passed and the menu. Shanila says, “The retest now passes at 100 percent. Its event two belongs to this new run. Back on the original attempt, the engineer can still see the failure and its active alert.”

**3:05–3:30 · Return to the deck.** Shanila says, “That was the live S3, Lambda and DynamoDB path with the browser connected through FastAPI. We’ll use the same unit in a local clock replay for silence and recovery.”

**Point at** Keep Terminal A visible when pressing Enter. In the browser open Test runs, paste the printed serial into Search runs, and click Refresh after each terminal confirmation. At failure click the unit button in the original row. Point to Run timeline, EVT-002 and Error: MEM_TIMEOUT. In Alerts & incidents, select Active and match the printed alert ID. At retest click the unit button on the -RETEST row and show Passed and 100%. Re-select the original Failed row.

**Browser sequence**

1. Click **Test runs** in the sidebar. Paste the printed `CT-DEMO-…` into the **Search runs** field, whose placeholder reads **Search unit, run, step…**. Use **Refresh** at the top right after the terminal confirms each update. The original row starts with Running and **Last event** `EVT-001`.
2. At failure, click the serial button on the row whose **Unit / run** cell contains the original ID. In **Run timeline**, show `EVT-002`, the second stage and **Error: MEM_TIMEOUT**. In **Alerts & incidents**, choose **Active** in the alert filter. Match the **Test Failed** alert against the ID shown in Terminal A. The timeline also has a **Related alerts** box.
3. When the new attempt is Running, keep the search filter on the same serial. Point to the original Failed row and the separate `-RETEST` Running row. When the launcher reports the retest Passed, refresh, select the serial button on the `-RETEST` row, and show **Last reported progress** at 100% and the Passed event. Re-select the original to leave its Failed timeline visible.

**Brief fallback** If the dashboard is unavailable or a live update holds for roughly 25 seconds, switch to slide 07 using the link or one slide back. Say “This is a recorded AWS-backed rehearsal.” Show the two rows, the original timeline, and the active incident. If the API is available, the history read below shows the same original-report fields. Continue to slide 09 from the deck.

```bash
curl -fsS "http://127.0.0.1:8000/runs/${DEMO_RUN}/history" | python3 -m json.tool
```

Use the API base URL printed in Terminal A when running on alternate ports. Use the recorded capture if the API has gone offline.

**Handoff** “Michael, switch to Terminal B for the simulated clock.”

**Evidence** scripts/demo.py quick(), README.md, and the fresh AWS-backed rehearsal. The standard launcher was also exercised for the verified report.

## 09 · Simulated clock · Stall and recovery

**Speaker** Michael Pham-Tran · Monitoring and Terminal B  
**Time** 01:05 · 11:05–12:10

### Say and do

We are switching to a local simulated clock. This uses the same monitoring rules and the same unit serial, with an attempt ID ending in STALL. The replay advances directly to the ten-minute check. Look at the first two times. The station’s last report was at eighteen-oh-five-oh-three UTC. At eighteen-fifteen-oh-three it had been quiet for exactly 600 seconds. The attempt became Stalled, and missing update was Active.

The fixture then delivers a fresh report. The attempt goes back to Running. The resolved record retains the same alert ID and original opening time. That makes the start and end of the interruption traceable. This terminal output comes from the local rules. The report also records a real scheduled AWS recovery.

**Point at** In Terminal B run replay_stall with the fresh unit and original run from Terminal A. Point to 600 s silence, missing_update Active, same alert Resolved and opened_at. If the terminal is unavailable, show the verified simulation output summarized on the slide.

**Terminal B command**

```bash
replay_stall "$DEMO_UNIT" "$DEMO_RUN"
```

If slide 08 used the recording, use its exact serial and original run.

```bash
replay_stall CT-DEMO-43E688F83FE8 RUN-DEMO-43E688F83FE8
```

The output must show a Stalled run with one Active `missing_update`, then Running with the same alert Resolved. The slide contains the verified output for the recording’s serial if Terminal B is unavailable.

**Handoff** “Maithili, walk us through the tests and the evidence for the other layers.”

**Evidence** Verified report §§5.2 and 6.2. monitoring/__main__.py and monitoring/input/demo_events.json, replayed locally with the presentation unit.

## 10 · What we verified

**Speaker** Maithili Divecha · API and verification  
**Time** 01:05 · 12:10–13:15

### Say and do

We reran 59 automated tests on the integrated commit. Thirty ingestion tests cover the file contract, duplicates and conflicts. Sixteen monitoring tests cover state transitions, indexed alerts, and recovery when stream and scheduled writes compete. Seven API tests cover response shapes, ordered history and a missing-run response. The dashboard’s six tests cover data validation and retaining a successful snapshot. The production build also succeeded.

We verified three kinds of behavior. The AWS-backed demo exercised the real pipeline. In a separate local integration check, a live HTTP connection to a JSON-backed FastAPI process retained the browser data through an outage and resumed on restart. The clock replay tested the exact silence boundary.

**Point at** Read the four pass counts and the build result. Point to the passing test screenshot and the evidence labels AWS-backed, local HTTP, and simulated clock.

**Handoff** “Anshita, what would we address before using this on a production line?”

**Evidence** Verified report Tables 2–3 and §6. Repository dashboard/output/screenshots/local_api/11_production_build.png.

## 11 · Limits before production

**Speaker** Anshita Shah · Ingestion and deployment scope  
**Time** 01:00 · 13:15–14:15

### Say and do

The prototype uses synthetic station reports and a local web tier. Extending it to manufacturing scale would raise three issues. First, the history endpoint and dashboard selection assume a run ID is globally unique. We would carry the full unit-and-run identity through the API. Second, the API currently reads one scan page per table. Indexed history queries and paginated reads would keep a growing dataset complete.

Third, clean provisioning needs the same current-run key as the live deployment. The integrated ingestion setup still declares unit_sn, while the live table and monitoring use unit_id. The demo deploy validates and reuses the live tables. Those changes would support more stations and a repeatable deployment.

**Point at** Point to the run-ID assumption, the one-page API read, and the unit_sn versus unit_id difference. Note that current cloud evidence came from the existing team deployment.

**Handoff** “Shanila, bring us back to the engineer’s original question.”

**Evidence** Verified report §7. api/database.py, api/main.py, ingestion/infra/aws_setup.py, scripts/deploy.py and Person 1 branch 4c3582a.

## 12 · Does this unit need attention?

**Speaker** Shanila Nehlin · Dashboard and close  
**Time** 00:45 · 14:15–15:00

### Say and do

The original attempt failed at the second test stage with MEM_TIMEOUT. Its failure alert is still active and gives the engineer a specific attempt to investigate. The retest passed at 100 percent on its own run ID. Both outcomes remain visible for the same unit.

The platform turns a station file into a traceable history, an attempt state, and an alert that engineers can follow. In the stall case, a fresh report resolved the existing incident and preserved its opening record. That is the operational result we wanted to demonstrate. Thank you. We’re happy to take questions.

**Point at** Point to the Failed original and its active alert, then the Passed retest. Finish on the single unit serial over both records.

**Handoff** End the presentation and invite questions. Keep the selected original attempt available in the browser.

**Evidence** Verified report §8 and the AWS-backed rehearsal readback.

## Appendix · Terminal B setup and alternate launcher

### Simulated clock function

Paste this function into Terminal B offstage. It extracts the committed monitoring code into a temporary checkout, uses the same unit serial and a local `-STALL` attempt, and checks both alert snapshots before printing them. The fixture clocks advance in the replay.

```bash
replay_stall() {
  local sim_dir
  sim_dir="$(mktemp -d -t cmpe272-stall.XXXXXX)" || return
  (set -o pipefail; git archive 67a7590 monitoring | tar -x -C "$sim_dir") || return

  python3 - "$sim_dir" "$1" "$2" <<'PY' || return
import json
from pathlib import Path
import sys

root = Path(sys.argv[1])
unit, run = sys.argv[2], sys.argv[3] + "-STALL"
source = json.loads((root / "monitoring/input/demo_events.json").read_text())
records = []
for entry in source:
    if "check_at" in entry:
        records.append(entry)
    elif entry["run_id"] == "RUN-1044":
        records.append(dict(entry, unit_id=unit, run_id=run))
(root / "stall.json").write_text(json.dumps(records))
PY

  (cd "$sim_dir" && python3 -B -m monitoring stall.json --timeout-seconds 600) || return

  python3 - "$sim_dir" "$1" "$2" <<'PY'
import json
from datetime import datetime
from pathlib import Path
import sys

output = Path(sys.argv[1]) / "monitoring/output"
unit, run = sys.argv[2], sys.argv[3] + "-STALL"

def read_state(directory):
    runs = json.loads((directory / "current_runs.json").read_text())["runs"]
    alerts = json.loads((directory / "alerts.json").read_text())["alerts"]
    row, = (row for row in runs if row["unit_id"] == unit and row["run_id"] == run)
    alert, = (alert for alert in alerts
              if alert["run_id"] == run and alert["reason"] == "missing_update")
    return row, alert

before, active = read_state(output / "during_stall")
after, resolved = read_state(output)
assert before["state"] == "stalled" and after["state"] == "running"
assert active["resolved_at"] is None and resolved["resolved_at"]
assert (active["alert_id"], active["opened_at"]) == (resolved["alert_id"], resolved["opened_at"])
silence = datetime.fromisoformat(active["opened_at"]) - datetime.fromisoformat(before["last_received_at"])
assert silence.total_seconds() == 600
print("SIMULATED CLOCK | LOCAL MONITORING REPLAY")
print(f"{unit} / {run}")
print(f"{before['last_received_at']}  last report: running")
print(f"{active['opened_at']}  {int(silence.total_seconds())} s silence: stalled | missing_update Active")
print(f"{resolved['resolved_at']}  fresh {after['last_event_id']}: running | same alert Resolved")
print(f"alert_id   {active['alert_id']}")
print(f"opened_at  {active['opened_at']} (unchanged)")
PY
}
```

**Verified output for the deck’s rehearsal unit**

```text
SIMULATED CLOCK | LOCAL MONITORING REPLAY
CT-DEMO-43E688F83FE8 / RUN-DEMO-43E688F83FE8-STALL
2026-11-28T18:05:03Z  last report: running
2026-11-28T18:15:03Z  600 s silence: stalled | missing_update Active
2026-11-28T18:17:03Z  fresh EVT-007: running | same alert Resolved
alert_id   ALT-dbb7299607223d09a0b7c20e241c8e1fda1df80b448bb3740c3d6b6637f6b4e1
opened_at  2026-11-28T18:15:03Z (unchanged)
```

### Alternate loopback ports

Use this offstage from the repository root if either default port is occupied. This is the archived launcher used for the fresh AWS rehearsal in the deck. The temporary copy uses API port 18080 and browser port 15175.

```bash
demo_checkout="$(mktemp -d -t cmpe272-live.XXXXXX)"
demo_python="$PWD/.venv/bin/python"
(set -o pipefail; git archive 67a7590 | tar -x -C "$demo_checkout") &&
  sed -i 's/8000/18080/g; s/5173/15175/g' "$demo_checkout/scripts/demo.py" &&
  npm --prefix "$demo_checkout/dashboard" ci --no-audit --no-fund &&
  (cd "$demo_checkout" && "$demo_python" -B -m scripts.demo)
```

Open [the alternate dashboard](http://127.0.0.1:15175/) with [its FastAPI docs](http://127.0.0.1:18080/docs) and follow the same `quick` prompts. Use `quit` at the launcher prompt after the presentation to close its local processes.

### Evidence for rehearsal and questions

- The source tree includes the final dashboard update at `2a4bb2d` and the demo and deploy scripts at `f7aec5e`. [Pinned repository](https://github.com/michaelphamtransjsu/CMPE272_final_project/tree/67a7590f46db765d9c5170648ffb0cc8afaa0890)
- The source screenshot on slide 10 is a repository record of the six dashboard tests and Vite build. The full 59-test rerun and the AWS, local HTTP, and simulated results are documented in the final report. [Repository screenshot](https://github.com/michaelphamtransjsu/CMPE272_final_project/blob/67a7590/dashboard/output/screenshots/local_api/11_production_build.png) · [Final report](CMPE272_Final_Report.docx)
- The station JSON on slide 04 is the actual AWS rehearsal upload. Its local replay returned accepted, duplicate, conflict, and rejected in that order and stored one event. The API excerpt on slide 06 and the dashboard in slide 07 use that same rehearsal unit.
