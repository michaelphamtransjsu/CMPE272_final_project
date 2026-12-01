from datetime import datetime


def parse_timestamp(timestamp):
    """
    Convert an ISO timestamp such as
    2026-11-29T18:02:00Z
    into a Python datetime object.
    """
    return datetime.fromisoformat(
        timestamp.replace("Z", "+00:00")
    )


def calculate_metrics(events):
    # --------------------------------------------------
    # 1. Organize events and identify completed runs
    # --------------------------------------------------

    passed_runs = set()
    failed_runs = set()

    events_by_run = {}

    for event in events:
        run_id = event["run_id"]
        status = event["reported_status"]

        # Group events by run.
        if run_id not in events_by_run:
            events_by_run[run_id] = []

        events_by_run[run_id].append(event)

        # Record terminal run states.
        if status == "passed":
            passed_runs.add(run_id)

        elif status == "failed":
            failed_runs.add(run_id)

    # --------------------------------------------------
    # 2. Pass rate
    # --------------------------------------------------

    completed_runs = len(passed_runs) + len(failed_runs)

    if completed_runs == 0:
        pass_rate = 0.0
    else:
        pass_rate = (
            len(passed_runs) / completed_runs
        ) * 100

    # --------------------------------------------------
    # 3. Average test duration
    # --------------------------------------------------

    durations = []

    for run_id, run_events in events_by_run.items():

        running_events = [
            event
            for event in run_events
            if event["reported_status"] == "running"
        ]

        terminal_events = [
            event
            for event in run_events
            if event["reported_status"] in ["passed", "failed"]
        ]

        if running_events and terminal_events:

            first_running = min(
                running_events,
                key=lambda event: event["reported_at"]
            )

            final_event = max(
                terminal_events,
                key=lambda event: event["reported_at"]
            )

            start_time = parse_timestamp(
                first_running["reported_at"]
            )

            end_time = parse_timestamp(
                final_event["reported_at"]
            )

            duration_seconds = (
                end_time - start_time
            ).total_seconds()

            # Protect against bad/out-of-order timestamps.
            if duration_seconds >= 0:
                durations.append(duration_seconds)

    if durations:
        average_duration = (
            sum(durations) / len(durations)
        )
    else:
        average_duration = 0.0

    # --------------------------------------------------
    # 4. Average upload delay
    # --------------------------------------------------

    upload_delays = []

    for event in events:

        reported_at = event.get("reported_at")
        received_at = event.get("received_at")

        if reported_at and received_at:

            reported_time = parse_timestamp(reported_at)
            received_time = parse_timestamp(received_at)

            delay_seconds = (
                received_time - reported_time
            ).total_seconds()

            if delay_seconds >= 0:
                upload_delays.append(delay_seconds)

    if upload_delays:
        average_upload_delay = (
            sum(upload_delays) / len(upload_delays)
        )
    else:
        average_upload_delay = 0.0

    # --------------------------------------------------
    # 5. Failure counts by error code
    # --------------------------------------------------

    failure_counts = {}

    for run_id, run_events in events_by_run.items():

        failed_events = [
            event
            for event in run_events
            if event["reported_status"] == "failed"
        ]

        if not failed_events:
            continue

        # Use the final failure for the run so one run is
        # not counted multiple times.
        final_failure = max(
            failed_events,
            key=lambda event: event["reported_at"]
        )

        error_code = final_failure.get("error_code")

        if error_code:
            if error_code not in failure_counts:
                failure_counts[error_code] = 0

            failure_counts[error_code] += 1

    # --------------------------------------------------
    # 6. Return dashboard-ready metrics
    # --------------------------------------------------

    return {
        "pass_rate_pct": round(pass_rate, 2),
        "average_duration_seconds": round(
            average_duration, 2
        ),
        "average_upload_delay_seconds": round(
            average_upload_delay, 2
        ),
        "failure_counts_by_code": failure_counts
    }