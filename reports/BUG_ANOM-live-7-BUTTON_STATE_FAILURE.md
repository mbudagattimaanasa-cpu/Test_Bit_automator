# QA Ticket: Button State Failure

* **Anomaly ID:** ANOM-live-7-BUTTON_STATE_FAILURE
* **Timestamp:** 2026-12-05T19:00:13Z
* **Severity:** High

### Summary
B2 was activated, but isPressed remained false.

### Expected
* Not specified in evidence (`null`)

### Actual
* Player Position: X = 13.634988784790039, Y = -9.685004234313965
* hasKey: `false`
* button1Pressed: `false`
* button2Pressed: `false`
* exitUnlocked: `true`

### Reproduction Steps
* No actions recorded in recent actions.

### Telemetry
* Test Run ID: `live`
* Rule ID: `BUTTON_STATE_FAILURE`
* Rule Name: `Button State Failure`
* Detection Status: `confirmed`
* Game Time: `22.195` (from state snapshot)
* Limitations: Captured from live Unity BugReportManager (bridge/bug_reports.jsonl).

### Action History
* No action history recorded (`recentActions` is empty).

### Hypothesis (Root-Cause Discussion)
* *Hypothesis:* The activation event for button 2 may have triggered the exit unlock state without updating the local boolean flag `button2Pressed` to `true`.

### Suggested Investigation
* Verify the event listener and state update logic for button 2 activation when `exitUnlocked` is set to `true`.

### Missing Evidence
* Expected behavior definition (`expected` is null).
* Action history leading up to the anomaly (`recentActions` is empty).
