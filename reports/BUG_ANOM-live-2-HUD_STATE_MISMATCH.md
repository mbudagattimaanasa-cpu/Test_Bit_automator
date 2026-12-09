### Title
QA Ticket: HUD State Mismatch (ANOM-live-2-HUD_STATE_MISMATCH)

### Anomaly ID
`ANOM-live-2-HUD_STATE_MISMATCH`

### Timestamp
`2026-12-05T19:00:13Z`

### Severity
Medium

### Summary
HUD key status does not match the player's actual hasKey state.

### Expected
`null` *(Not specified in evidence)*

### Actual
- `playerX`: `0.0`
- `playerY`: `0.0`
- `hasKey`: `false`
- `button1Pressed`: `false`
- `button2Pressed`: `false`
- `exitUnlocked`: `true`

### Reproduction Steps
*(None recorded in evidence)*

### Telemetry
- Test Run ID: `live`
- Rule ID: `HUD_STATE_MISMATCH`
- Rule Name: `Hud State Mismatch`
- Detection Status: `confirmed`

### Action History
*(No recent actions recorded)*

### Hypothesis
*(Root-cause discussion):* The exit is unlocked (`exitUnlocked: true`) while the player does not have the key (`hasKey: false`), which may indicate a desynchronization between the game logic state and the UI/HUD display or an erroneous initialization of the exit state at game time `0.0`.

### Suggested Investigation
- Check the `BugReportManager` bridge (`bridge/bug_reports.jsonl`) for initialization scripts governing `exitUnlocked` and `hasKey`.
- Verify the event listeners responsible for updating the HUD when `exitUnlocked` is true versus when `hasKey` changes.

### Missing Evidence
- Expected values were not provided (`null`).
- No action history was captured prior to the anomaly.
