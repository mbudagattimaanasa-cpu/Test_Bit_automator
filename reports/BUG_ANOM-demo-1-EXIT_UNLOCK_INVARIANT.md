# BUG: Exit unlocked before required conditions

- Anomaly ID: `ANOM-demo-1-EXIT_UNLOCK_INVARIANT`
- Timestamp: `2026-10-21T18:00:00Z`
- Test run: `demo`
- Rule: `EXIT_UNLOCK_INVARIANT` (Exit unlocked before required conditions)
- Detection status: `confirmed`
- Severity (from watchdog evidence): `high`

## Summary

Exit became unlocked without both hasKey and button1Pressed.

## Expected behavior

```json
{
  "hasKey": true,
  "button1Pressed": true,
  "exitUnlocked": false
}
```

## Actual observed behavior

```json
{
  "hasKey": false,
  "button1Pressed": false,
  "exitUnlocked": true
}
```

## Reproduction steps (from recorded actions)

- Launch the Unity test scene in Play mode with the same seeded-bug flags.
- 1. Issue `MOVE_RIGHT` (player at -6.0, 0.0).
- Observe whether the watchdog rule listed in this ticket fires again.

## Seeded-bug configuration

```json
{
  "keyPickupFails": false,
  "buttonActivationFails": false,
  "prematureExitUnlock": true,
  "movementCommandsIneffective": false
}
```

## Recent action history

```json
[
  {
    "seq": 1,
    "command": "MOVE_RIGHT",
    "playerX": -6.0,
    "playerY": 0.0
  }
]
```

## Relevant state snapshots

```json
[
  {
    "playerX": -6.0,
    "playerY": 0.0,
    "hasKey": false,
    "exitUnlocked": true
  }
]
```

## Potential root cause

**Hypothesis, not an observed fact.** Inspect whether a seeded bug is enabled and whether the recorded transition matches the watchdog rule.

## Suggested investigation

- Confirm the seeded-bug flags at the recorded timestamp.
- Replay the recorded command sequence against a fresh Play-mode session.
- Compare expected vs observed fields without changing gameplay code.

## Missing evidence and limitations

Fixture for local report generation. Not a live Unity detection.
