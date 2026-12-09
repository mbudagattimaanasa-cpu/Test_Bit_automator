### Title
[QA Ticket] ANOM-live-1-INVALID_EXIT_UNLOCK: Exit unlocked while objectives incomplete

### Anomaly ID
`ANOM-live-1-INVALID_EXIT_UNLOCK`

### Timestamp
`2026-12-05T19:00:13Z`

### Severity
High

### Summary
Exit unlocked while required objectives were incomplete.

### Expected
* Not specified in the provided evidence.

### Actual
* `playerX`: `0.0`
* `playerY`: `0.0`
* `hasKey`: `false`
* `button1Pressed`: `false`
* `button2Pressed`: `false`
* `exitUnlocked`: `true`

### Reproduction Steps
* No actions recorded in the test run data.

### Telemetry
* Test Run ID: `live`
* Rule ID: `INVALID_EXIT_UNLOCK`
* Rule Name: `Invalid Exit Unlock`
* Detection Status: `confirmed`
* Captured Source: Live Unity BugReportManager (`bridge/bug_reports.jsonl`)

### Action History
* No recent actions recorded (`[]`).

### Hypothesis
* **Hypothesis:** The exit state (`exitUnlocked`) initialized to `true` at game start (`gameTime: 0.0`) despite player position (`0.0, 0.0`), missing the key (`hasKey: false`), and unpressed buttons (`button1Pressed: false`, `button2Pressed: false`).

### Suggested Investigation
* Investigate the initial state configuration for the exit unlock logic at `gameTime: 0.0`.
* Check state machine initialization or default inspector values for the exit condition scripts.

### Missing Evidence
* Player input logs preceding the timestamp.
* Level design specifications regarding default exit states.
