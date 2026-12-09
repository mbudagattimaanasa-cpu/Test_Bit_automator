### Title
Key State Failure: Key interaction occurred while player.hasKey remained false

### Anomaly ID
ANOM-live-4-KEY_STATE_FAILURE

### Timestamp
2026-12-05T19:00:13Z

### Severity
high

### Summary
Key interaction occurred, but player.hasKey remained false.

### Expected
*Not specified in evidence.*

### Actual
* Player Position: `X: 13.785017967224121`, `Y: 10.185002326965332`
* `hasKey`: `false`
* `button1Pressed`: `false`
* `button2Pressed`: `false`
* `exitUnlocked`: `true`

### Reproduction Steps
*No recent actions recorded in the evidence.*

### Telemetry
* **Test Run ID:** `live`
* **Rule ID:** `KEY_STATE_FAILURE` (Key State Failure)
* **Detection Status:** `confirmed`
* **Limitations:** Captured from live Unity BugReportManager (bridge/bug_reports.jsonl).

### Action History
*No actions recorded (`recentActions` is empty).*

### Hypothesis
* **Root-Cause Hypothesis:** The exit unlocked state (`exitUnlocked: true`) and key interaction may have updated independently of the player's inventory state (`hasKey: false`), or the key state failed to synchronize upon pickup.

### Suggested Investigation
* Review the event handling logic for key pickups to determine why `exitUnlocked` became true while `hasKey` remained false.
* Check state synchronization between the world key object and the player inventory component.

### Missing Evidence
* Expected behavior definition (null in source).
* Action history leading up to the anomaly (`recentActions` is empty).
* Seeded bugs metadata (`seededBugs` is null).
