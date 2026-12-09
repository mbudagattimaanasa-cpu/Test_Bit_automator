# BUG: Exit Unlocked Prematurely

- Anomaly ID: `ANOM-run_01-3-INVALID_EXIT_UNLOCK`
- Timestamp: `2026-11-03T00:17:30Z`
- Test run: `run_01`
- Rule: `INVALID_EXIT_UNLOCK` (Exit Unlocked Prematurely)
- Detection status: `confirmed`
- Severity (from watchdog evidence): `high`

## Summary

Exit door unlocked while required objectives (key & 2 buttons) were incomplete.

## Expected behavior

```json
{
  "hasKey": true,
  "button1Pressed": true,
  "button2Pressed": true
}
```

## Actual observed behavior

```json
{
  "hasKey": true,
  "button1Pressed": false,
  "button2Pressed": false,
  "exitUnlocked": true
}
```

## Reproduction steps (from recorded actions)

- Launch the Unity test scene in Play mode with the same seeded-bug flags.
- 1. Issue `MOVE_RIGHT` (player at 3.5, 0.0).
- 2. Issue `STOP` (player at 3.5, 0.0).
- Observe whether the watchdog rule listed in this ticket fires again.

## Seeded-bug configuration

```json
{
  "keyPickupBug": false,
  "buttonStateBug": false,
  "exitUnlockBug": true,
  "collisionBug": false,
  "hudStateBug": false
}
```

## Recent action history

```json
[
  {
    "seq": 48,
    "command": "MOVE_RIGHT",
    "playerX": 3.5,
    "playerY": 0.0,
    "gameTime": 11.8
  },
  {
    "seq": 49,
    "command": "STOP",
    "playerX": 3.5,
    "playerY": 0.0,
    "gameTime": 12.0
  }
]
```

## Relevant state snapshots

```json
[
  {
    "seq": 50,
    "playerX": 3.5,
    "playerY": 0.0,
    "hasKey": true,
    "button1Pressed": false,
    "button2Pressed": false,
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

Captured at detection time with rolling evidence buffer. Replay is best-effort.
