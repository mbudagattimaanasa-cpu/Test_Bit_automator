# BUG: HUD Display Contradicts Actual Game State

- Anomaly ID: `ANOM-run_01-4-HUD_STATE_MISMATCH`
- Timestamp: `2026-11-03T00:18:45Z`
- Test run: `run_01`
- Rule: `HUD_STATE_MISMATCH` (HUD Display Contradicts Actual Game State)
- Detection status: `confirmed`
- Severity (from watchdog evidence): `medium`

## Summary

HUD key status (False) contradicts actual game state (hasKey=True).

## Expected behavior

```json
{
  "hudShowsKeyCollected": true
}
```

## Actual observed behavior

```json
{
  "hudShowsKeyCollected": false,
  "actualHasKey": true
}
```

## Reproduction steps (from recorded actions)

- Launch the Unity test scene in Play mode with the same seeded-bug flags.
- 1. Issue `MOVE_RIGHT` (player at 3.5, 0.0).
- Observe whether the watchdog rule listed in this ticket fires again.

## Seeded-bug configuration

```json
{
  "keyPickupBug": false,
  "buttonStateBug": false,
  "exitUnlockBug": false,
  "collisionBug": false,
  "hudStateBug": true
}
```

## Recent action history

```json
[
  {
    "seq": 60,
    "command": "MOVE_RIGHT",
    "playerX": 3.5,
    "playerY": 0.0,
    "gameTime": 15.0
  }
]
```

## Relevant state snapshots

```json
[
  {
    "seq": 61,
    "playerX": 3.5,
    "playerY": 0.0,
    "hasKey": true,
    "hudShowsKeyCollected": false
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
