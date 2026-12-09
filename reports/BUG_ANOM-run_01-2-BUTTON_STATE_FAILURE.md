# BUG: Button Activation State Failure

- Anomaly ID: `ANOM-run_01-2-BUTTON_STATE_FAILURE`
- Timestamp: `2026-11-03T00:16:10Z`
- Test run: `run_01`
- Rule: `BUTTON_STATE_FAILURE` (Button Activation State Failure)
- Detection status: `confirmed`
- Severity (from watchdog evidence): `high`

## Summary

B1 collision occurred, but isPressed remained false.

## Expected behavior

```json
{
  "button": "B1",
  "isPressed": true
}
```

## Actual observed behavior

```json
{
  "button": "B1",
  "isPressed": false
}
```

## Reproduction steps (from recorded actions)

- Launch the Unity test scene in Play mode with the same seeded-bug flags.
- 1. Issue `MOVE_UP` (player at 0.0, 3.2).
- 2. Issue `MOVE_UP` (player at 0.0, 3.5).
- Observe whether the watchdog rule listed in this ticket fires again.

## Seeded-bug configuration

```json
{
  "keyPickupBug": false,
  "buttonStateBug": true,
  "exitUnlockBug": false,
  "collisionBug": false,
  "hudStateBug": false
}
```

## Recent action history

```json
[
  {
    "seq": 32,
    "command": "MOVE_UP",
    "playerX": 0.0,
    "playerY": 3.2,
    "gameTime": 8.2
  },
  {
    "seq": 33,
    "command": "MOVE_UP",
    "playerX": 0.0,
    "playerY": 3.5,
    "gameTime": 8.5
  }
]
```

## Relevant state snapshots

```json
[
  {
    "seq": 34,
    "playerX": 0.0,
    "playerY": 3.5,
    "button1Pressed": false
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
