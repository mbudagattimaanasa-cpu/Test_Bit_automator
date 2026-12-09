# BUG: Key Pickup State Failure

- Anomaly ID: `ANOM-run_01-1-KEY_STATE_FAILURE`
- Timestamp: `2026-11-03T00:15:00Z`
- Test run: `run_01`
- Rule: `KEY_STATE_FAILURE` (Key Pickup State Failure)
- Detection status: `confirmed`
- Severity (from watchdog evidence): `high`

## Summary

Key collision occurred, but player.hasKey remained false.

## Expected behavior

```json
{
  "hasKey": true
}
```

## Actual observed behavior

```json
{
  "hasKey": false
}
```

## Reproduction steps (from recorded actions)

- Launch the Unity test scene in Play mode with the same seeded-bug flags.
- 1. Issue `MOVE_RIGHT` (player at 3.2, 0.0).
- 2. Issue `MOVE_RIGHT` (player at 3.5, 0.0).
- Observe whether the watchdog rule listed in this ticket fires again.

## Seeded-bug configuration

```json
{
  "keyPickupBug": true,
  "buttonStateBug": false,
  "exitUnlockBug": false,
  "collisionBug": false,
  "hudStateBug": false
}
```

## Recent action history

```json
[
  {
    "seq": 15,
    "command": "MOVE_RIGHT",
    "playerX": 3.2,
    "playerY": 0.0,
    "gameTime": 4.0
  },
  {
    "seq": 16,
    "command": "MOVE_RIGHT",
    "playerX": 3.5,
    "playerY": 0.0,
    "gameTime": 4.2
  }
]
```

## Relevant state snapshots

```json
[
  {
    "seq": 17,
    "playerX": 3.5,
    "playerY": 0.0,
    "hasKey": false,
    "keyPresent": false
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
