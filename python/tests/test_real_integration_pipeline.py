"""Comprehensive integration test for the bridge, agents, anomaly processor, and QA reporter."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest

import command_bridge
import jsonl_reader
import paths
import utility_agent
import anomaly_processor
import gemini_bug_reporter


class TestEndToEndIntegrationPipeline(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="game_test_integration_")
        self.bridge_dir = os.path.join(self.test_dir, "bridge")
        self.evidence_dir = os.path.join(self.test_dir, "evidence")
        self.reports_dir = os.path.join(self.test_dir, "reports")
        os.makedirs(self.bridge_dir, exist_ok=True)
        os.makedirs(self.evidence_dir, exist_ok=True)
        os.makedirs(self.reports_dir, exist_ok=True)

        self.cmd_file = os.path.join(self.bridge_dir, "ai_command.txt")
        self.log_file = os.path.join(self.bridge_dir, "game_state_log.jsonl")
        self.anom_file = os.path.join(self.bridge_dir, "anomalies.jsonl")

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_command_bridge_atomic_write_and_normalize(self):
        # 1. Normalization
        self.assertEqual(command_bridge.normalize_command("move_up\n"), "MOVE_UP")
        self.assertEqual(command_bridge.normalize_command("  STOP  "), "STOP")
        self.assertIsNone(command_bridge.normalize_command("INVALID_CMD"))

        # 2. Atomic write
        command_bridge.write_command(self.cmd_file, "MOVE_RIGHT")
        self.assertTrue(os.path.isfile(self.cmd_file))
        with open(self.cmd_file, "r", encoding="utf-8") as f:
            content = f.read().strip()
        self.assertEqual(content, "MOVE_RIGHT")

        # 3. Stop command
        command_bridge.write_stop_if_possible(self.cmd_file)
        with open(self.cmd_file, "r", encoding="utf-8") as f:
            content = f.read().strip()
        self.assertEqual(content, "STOP")

    def test_telemetry_stream_and_utility_agent_target_progression(self):
        agent = utility_agent.UtilityAgent(cell_size=0.5)

        # Telemetry snapshot 1: Initial state in Level_01
        # Player at (0, 0), Key at (4, 0), uncollected
        snap1 = {
            "seq": 1,
            "timestamp": 1.0,
            "playerX": 0.0,
            "playerY": 0.0,
            "velocityX": 0.0,
            "velocityY": 0.0,
            "hasKey": False,
            "button1Pressed": False,
            "button2Pressed": False,
            "exitUnlocked": False,
            "aiControlEnabled": True,
            "command": "STOP",
            "hudShowsKeyCollected": False,
            "keyPresent": True,
            "keyX": 4.0,
            "keyY": 0.0,
            "button1X": 0.0,
            "button1Y": 4.0,
            "button2X": -4.0,
            "button2Y": 0.0,
            "exitX": 0.0,
            "exitY": -4.0,
        }

        # Append to log
        with open(self.log_file, "w", encoding="utf-8") as f:
            f.write(json.dumps(snap1) + "\n")

        # Reader retrieves it
        reader = jsonl_reader.JsonlStateReader(self.log_file)
        read_state = reader.read_last_state()
        self.assertIsNotNone(read_state)
        self.assertEqual(read_state["seq"], 1)

        # Agent observes and targets key
        agent.observe(read_state)
        target = utility_agent.infer_target(read_state)
        self.assertEqual(target, (4.0, 0.0), "Agent should target Key when uncollected")

        action, scores = agent.select_action(read_state)
        # Moving right toward (4, 0) should score higher than moving left
        self.assertGreater(scores["MOVE_RIGHT"], scores["MOVE_LEFT"])

        # Telemetry snapshot 2: Key collected! Next target should be Button 1
        snap2 = dict(snap1)
        snap2["seq"] = 2
        snap2["hasKey"] = True
        snap2["keyPresent"] = False
        target2 = utility_agent.infer_target(snap2)
        self.assertEqual(target2, (0.0, 4.0), "Agent should target Button 1 after collecting key")

        # Telemetry snapshot 3: Button 1 pressed! Next target should be Button 2
        snap3 = dict(snap2)
        snap3["seq"] = 3
        snap3["button1Pressed"] = True
        target3 = utility_agent.infer_target(snap3)
        self.assertEqual(target3, (-4.0, 0.0), "Agent should target Button 2 after Button 1")

        # Telemetry snapshot 4: Button 2 pressed! Next target should be Exit
        snap4 = dict(snap3)
        snap4["seq"] = 4
        snap4["button2Pressed"] = True
        target4 = utility_agent.infer_target(snap4)
        self.assertEqual(target4, (0.0, -4.0), "Agent should target Exit after all buttons are pressed")

    def test_anomaly_evidence_ingestion_and_qa_report_generation(self):
        # Create a frozen anomaly payload adhering to the AnomalyDetector schema
        anomaly_id = "ANOM-testrun-1-INVALID_EXIT_UNLOCK"
        evidence_payload = {
            "anomalyId": anomaly_id,
            "ruleId": "INVALID_EXIT_UNLOCK",
            "ruleName": "Exit Unlocked Prematurely",
            "timestamp": "2026-11-02T00:30:00Z",
            "testRunId": "testrun-1",
            "gameTime": 14.5,
            "severity": "high",
            "detectionStatus": "confirmed",
            "summary": "Exit door unlocked while required objectives (key & 2 buttons) were incomplete.",
            "expected": {"hasKey": True, "button1Pressed": True, "button2Pressed": True},
            "observed": {"hasKey": True, "button1Pressed": False, "button2Pressed": False, "exitUnlocked": True},
            "recentActions": [
                {"seq": 10, "command": "MOVE_UP", "playerX": 1.0, "playerY": 2.0, "gameTime": 14.1},
                {"seq": 11, "command": "MOVE_RIGHT", "playerX": 1.5, "playerY": 2.0, "gameTime": 14.4},
            ],
            "stateSnapshots": [
                {"seq": 50, "playerX": 1.5, "playerY": 2.0, "hasKey": True, "exitUnlocked": True}
            ],
            "seededBugs": {
                "keyPickupBug": False,
                "buttonStateBug": False,
                "exitUnlockBug": True,
                "collisionBug": False,
                "hudStateBug": False
            },
            "limitations": "Captured at detection time with rolling evidence buffer."
        }

        # Write to anomalies.jsonl and evidence/<id>.json
        evidence_file = os.path.join(self.evidence_dir, f"{anomaly_id}.json")
        with open(evidence_file, "w", encoding="utf-8") as f:
            json.dump(evidence_payload, f, indent=2)

        with open(self.anom_file, "w", encoding="utf-8") as f:
            f.write(json.dumps(evidence_payload) + "\n")

        # 1. Anomaly Processor test
        collected = anomaly_processor.collect_evidence(
            evidence_dir=self.evidence_dir,
            anomaly_log=self.anom_file
        )
        self.assertEqual(len(collected), 1)
        self.assertEqual(collected[0]["anomalyId"], anomaly_id)
        self.assertEqual(collected[0]["ruleId"], "INVALID_EXIT_UNLOCK")

        # 2. Local Markdown QA report generation test
        report_md = gemini_bug_reporter.build_local_report(evidence_payload)
        self.assertIn("# BUG: Exit Unlocked Prematurely", report_md)
        self.assertIn("INVALID_EXIT_UNLOCK", report_md)
        self.assertIn("Exit door unlocked while required objectives", report_md)
        self.assertIn("exitUnlockBug", report_md)
        self.assertIn("Seeded-bug configuration", report_md)
        self.assertIn("MOVE_RIGHT", report_md)

        # Write report and verify
        report_file = os.path.join(self.reports_dir, f"BUG_{anomaly_id}.md")
        with open(report_file, "w", encoding="utf-8") as f:
            f.write(report_md)
        self.assertTrue(os.path.isfile(report_file))


if __name__ == "__main__":
    unittest.main()
