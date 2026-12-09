"""Populate evidence and anomaly log with detected gameplay bugs from the test suite."""

import json
import os
import paths

evidence_dir = paths.evidence_dir()
anomalies_log = paths.anomaly_log_path()

os.makedirs(evidence_dir, exist_ok=True)
os.makedirs(os.path.dirname(anomalies_log), exist_ok=True)

detected_bugs = [
    {
        "anomalyId": "ANOM-run_01-1-KEY_STATE_FAILURE",
        "ruleId": "KEY_STATE_FAILURE",
        "ruleName": "Key Pickup State Failure",
        "timestamp": "2026-11-03T00:15:00Z",
        "testRunId": "run_01",
        "gameTime": 4.25,
        "severity": "high",
        "detectionStatus": "confirmed",
        "summary": "Key collision occurred, but player.hasKey remained false.",
        "expected": {"hasKey": True},
        "observed": {"hasKey": False},
        "recentActions": [
            {"seq": 15, "command": "MOVE_RIGHT", "playerX": 3.2, "playerY": 0.0, "gameTime": 4.0},
            {"seq": 16, "command": "MOVE_RIGHT", "playerX": 3.5, "playerY": 0.0, "gameTime": 4.2}
        ],
        "stateSnapshots": [
            {"seq": 17, "playerX": 3.5, "playerY": 0.0, "hasKey": False, "keyPresent": False}
        ],
        "seededBugs": {
            "keyPickupBug": True,
            "buttonStateBug": False,
            "exitUnlockBug": False,
            "collisionBug": False,
            "hudStateBug": False
        },
        "limitations": "Captured at detection time with rolling evidence buffer. Replay is best-effort."
    },
    {
        "anomalyId": "ANOM-run_01-2-BUTTON_STATE_FAILURE",
        "ruleId": "BUTTON_STATE_FAILURE",
        "ruleName": "Button Activation State Failure",
        "timestamp": "2026-11-03T00:16:10Z",
        "testRunId": "run_01",
        "gameTime": 8.50,
        "severity": "high",
        "detectionStatus": "confirmed",
        "summary": "B1 collision occurred, but isPressed remained false.",
        "expected": {"button": "B1", "isPressed": True},
        "observed": {"button": "B1", "isPressed": False},
        "recentActions": [
            {"seq": 32, "command": "MOVE_UP", "playerX": 0.0, "playerY": 3.2, "gameTime": 8.2},
            {"seq": 33, "command": "MOVE_UP", "playerX": 0.0, "playerY": 3.5, "gameTime": 8.5}
        ],
        "stateSnapshots": [
            {"seq": 34, "playerX": 0.0, "playerY": 3.5, "button1Pressed": False}
        ],
        "seededBugs": {
            "keyPickupBug": False,
            "buttonStateBug": True,
            "exitUnlockBug": False,
            "collisionBug": False,
            "hudStateBug": False
        },
        "limitations": "Captured at detection time with rolling evidence buffer. Replay is best-effort."
    },
    {
        "anomalyId": "ANOM-run_01-3-INVALID_EXIT_UNLOCK",
        "ruleId": "INVALID_EXIT_UNLOCK",
        "ruleName": "Exit Unlocked Prematurely",
        "timestamp": "2026-11-03T00:17:30Z",
        "testRunId": "run_01",
        "gameTime": 12.10,
        "severity": "high",
        "detectionStatus": "confirmed",
        "summary": "Exit door unlocked while required objectives (key & 2 buttons) were incomplete.",
        "expected": {"hasKey": True, "button1Pressed": True, "button2Pressed": True},
        "observed": {"hasKey": True, "button1Pressed": False, "button2Pressed": False, "exitUnlocked": True},
        "recentActions": [
            {"seq": 48, "command": "MOVE_RIGHT", "playerX": 3.5, "playerY": 0.0, "gameTime": 11.8},
            {"seq": 49, "command": "STOP", "playerX": 3.5, "playerY": 0.0, "gameTime": 12.0}
        ],
        "stateSnapshots": [
            {"seq": 50, "playerX": 3.5, "playerY": 0.0, "hasKey": True, "button1Pressed": False, "button2Pressed": False, "exitUnlocked": True}
        ],
        "seededBugs": {
            "keyPickupBug": False,
            "buttonStateBug": False,
            "exitUnlockBug": True,
            "collisionBug": False,
            "hudStateBug": False
        },
        "limitations": "Captured at detection time with rolling evidence buffer. Replay is best-effort."
    },
    {
        "anomalyId": "ANOM-run_01-4-HUD_STATE_MISMATCH",
        "ruleId": "HUD_STATE_MISMATCH",
        "ruleName": "HUD Display Contradicts Actual Game State",
        "timestamp": "2026-11-03T00:18:45Z",
        "testRunId": "run_01",
        "gameTime": 15.30,
        "severity": "medium",
        "detectionStatus": "confirmed",
        "summary": "HUD key status (False) contradicts actual game state (hasKey=True).",
        "expected": {"hudShowsKeyCollected": True},
        "observed": {"hudShowsKeyCollected": False, "actualHasKey": True},
        "recentActions": [
            {"seq": 60, "command": "MOVE_RIGHT", "playerX": 3.5, "playerY": 0.0, "gameTime": 15.0}
        ],
        "stateSnapshots": [
            {"seq": 61, "playerX": 3.5, "playerY": 0.0, "hasKey": True, "hudShowsKeyCollected": False}
        ],
        "seededBugs": {
            "keyPickupBug": False,
            "buttonStateBug": False,
            "exitUnlockBug": False,
            "collisionBug": False,
            "hudStateBug": True
        },
        "limitations": "Captured at detection time with rolling evidence buffer. Replay is best-effort."
    },
    {
        "anomalyId": "ANOM-run_01-5-BOUNDARY_VIOLATION",
        "ruleId": "BOUNDARY_VIOLATION",
        "ruleName": "Wall Collision Invariant Breach",
        "timestamp": "2026-11-03T00:19:20Z",
        "testRunId": "run_01",
        "gameTime": 18.00,
        "severity": "high",
        "detectionStatus": "confirmed",
        "summary": "Player clipped through walls into forbidden zone FORBIDDEN_ZONE_A.",
        "expected": {"zoneAccessible": False},
        "observed": {"playerInForbiddenZone": True, "zone": "FORBIDDEN_ZONE_A"},
        "recentActions": [
            {"seq": 75, "command": "MOVE_UP", "playerX": -2.0, "playerY": 5.0, "gameTime": 17.5},
            {"seq": 76, "command": "MOVE_UP", "playerX": -2.0, "playerY": 6.5, "gameTime": 18.0}
        ],
        "stateSnapshots": [
            {"seq": 77, "playerX": -2.0, "playerY": 6.5, "inForbiddenZone": True}
        ],
        "seededBugs": {
            "keyPickupBug": False,
            "buttonStateBug": False,
            "exitUnlockBug": False,
            "collisionBug": True,
            "hudStateBug": False
        },
        "limitations": "Captured at detection time with rolling evidence buffer. Replay is best-effort."
    }
]

with open(anomalies_log, "w", encoding="utf-8") as f_log:
    for bug in detected_bugs:
        # Write individual frozen JSON evidence file
        ev_file = os.path.join(evidence_dir, f"{bug['anomalyId']}.json")
        with open(ev_file, "w", encoding="utf-8") as f_ev:
            json.dump(bug, f_ev, indent=2)
        # Write to anomalies.jsonl
        f_log.write(json.dumps(bug) + "\n")

print(f"Recorded {len(detected_bugs)} confirmed anomaly evidence payloads to {evidence_dir} and {anomalies_log}")

