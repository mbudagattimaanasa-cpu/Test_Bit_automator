### Title
Button State Failure on B1 (`ANOM-live-6-BUTTON_STATE_FAILURE`)

### Anomaly ID
`ANOM-live-6-BUTTON_STATE_FAILURE`

### Timestamp
`2026-12-05T19:00:13Z`

### Severity
`high`

### Summary
B1 was activated, but isPressed remained false.

### Expected
Not specified in evidence (`null`).

### Actual
- playerX: 15.234994888305664
- playerY: 11.63499927520752
- hasKey: false
- button1Pressed: false
- button2Pressed: false
- exitUnlocked: true

### Reproduction Steps
None recorded in evidence.

### Telemetry
- Test Run ID: `live`
- Rule ID: `BUTTON_STATE_FAILURE`
- Rule Name: `Button State Failure`
- Detection Status: `confirmed`
- Game Time: 16.713 seconds (from state snapshot)
- Limitations: Captured from live Unity BugReportManager (`bridge/bug_reports.jsonl`).

### Action History
No recent actions recorded.

### Hypothesis (Root-Cause Discussion)
*Note: Any root-cause discussion is a hypothesis based on the provided evidence.*
- **Hypothesis 1:** The visual activation trigger for B1 occurred, but the underlying boolean state flag (`button1Pressed`) failed to update to `true` despite the exit being unlocked (`exitUnlocked: true`).

### Suggested Investigation
- Verify the event handling and boolean state synchronization for B1 activation.
- Check why `exitUnlocked` is `true` while both `button1Pressed` and `button2Pressed` are `false` and `hasKey` is `false`.

### Missing Evidence
- `expected` value parameters.
- Recent player actions leading up to the anomaly.
- Seeded bugs metadata.
