# BUG: Wall Collision Invariant Breach

- Anomaly ID: `ANOM-run_01-5-BOUNDARY_VIOLATION`
- Timestamp: `2026-11-03T00:19:20Z`
- Test run: `run_01`
- Rule: `BOUNDARY_VIOLATION` (Wall Collision Invariant Breach)
- Detection status: `confirmed`
- Severity (from watchdog evidence): `high`

## Summary

Player clipped through walls into forbidden zone FORBIDDEN_ZONE_A.

## Expected behavior

```json
{
  "zoneAccessible": false
}
```

## Actual observed behavior

```json
{
  "playerInForbiddenZone": true,
  "zone": "FORBIDDEN_ZONE_A"
}
```

## Reproduction steps (from recorded actions)

- Launch the Unity test scene in Play mode with the same seeded-bug flags.
- 1. Issue `MOVE_UP` (player at -2.0, 5.0).
- 2. Issue `MOVE_UP` (player at -2.0, 6.5).
- Observe whether the watchdog rule listed in this ticket fires again.

## Seeded-bug configuration

```json
{
  "keyPickupBug": false,
  "buttonStateBug": false,
  "exitUnlockBug": false,
  "collisionBug": true,
  "hudStateBug": false
}
```

## Recent action history

```json
[
  {
    "seq": 75,
    "command": "MOVE_UP",
    "playerX": -2.0,
    "playerY": 5.0,
    "gameTime": 17.5
  },
  {
    "seq": 76,
    "command": "MOVE_UP",
    "playerX": -2.0,
    "playerY": 6.5,
    "gameTime": 18.0
  }
]
```

## Relevant state snapshots

```json
[
  {
    "seq": 77,
    "playerX": -2.0,
    "playerY": 6.5,
    "inForbiddenZone": true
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
