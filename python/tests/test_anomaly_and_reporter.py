import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir)))

from anomaly_processor import (
    EvidenceError,
    collect_evidence,
    load_bug_reports,
    load_processed_ids,
    main as anomaly_main,
    save_processed_ids,
    validate_evidence,
)
from gemini_bug_reporter import ReporterError, build_local_report, generate_report
from run_utility_agent import run_loop
from utility_agent import UtilityAgent


SAMPLE = {
    "anomalyId": "ANOM-1-EXIT",
    "ruleId": "EXIT_UNLOCK_INVARIANT",
    "ruleName": "Exit unlocked early",
    "timestamp": "2026-10-21T00:00:00Z",
    "testRunId": "run-1",
    "severity": "high",
    "detectionStatus": "confirmed",
    "expected": {"exitUnlocked": False},
    "observed": {"exitUnlocked": True, "hasKey": False, "button1Pressed": False},
    "recentActions": [{"command": "MOVE_RIGHT", "playerX": 1.0, "playerY": 0.0}],
    "stateSnapshots": [{"hasKey": False, "exitUnlocked": True}],
    "seededBugs": {"prematureExitUnlock": True},
    "limitations": "No guaranteed replay.",
}


class EvidenceTests(unittest.TestCase):
    def test_validate_and_skip_malformed(self) -> None:
        validate_evidence(SAMPLE, source="sample")
        with self.assertRaises(EvidenceError):
            validate_evidence({"timestamp": "x"}, source="bad")
        with tempfile.TemporaryDirectory() as tmp:
            evidence_dir = os.path.join(tmp, "evidence")
            os.makedirs(evidence_dir)
            good = os.path.join(evidence_dir, "ANOM-1-EXIT.json")
            with open(good, "w", encoding="utf-8") as handle:
                json.dump(SAMPLE, handle)
            with open(os.path.join(evidence_dir, "broken.json"), "w", encoding="utf-8") as handle:
                handle.write("{not json")
            log = os.path.join(tmp, "anomalies.jsonl")
            with open(log, "w", encoding="utf-8") as handle:
                handle.write(json.dumps(SAMPLE) + "\n")
                handle.write("{incomplete\n")
            records = collect_evidence(evidence_dir=evidence_dir, anomaly_log=log)
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["anomalyId"], "ANOM-1-EXIT")

    def test_processed_index(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            index = os.path.join(tmp, ".processed_ids.json")
            save_processed_ids(index, ["A", "A", "B"])
            self.assertEqual(load_processed_ids(index), {"A", "B"})


class ReporterTests(unittest.TestCase):
    def test_local_report_contains_required_sections(self) -> None:
        markdown = build_local_report(SAMPLE)
        for token in (
            "ANOM-1-EXIT",
            "Expected behavior",
            "Actual observed behavior",
            "Hypothesis, not an observed fact",
            "MOVE_RIGHT",
            "Missing evidence",
        ):
            self.assertIn(token, markdown)

    def test_generate_local_and_dedup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path, markdown = generate_report(
                SAMPLE,
                reports_dir=tmp,
                model="unused",
                local_only=True,
                force=False,
            )
            self.assertTrue(os.path.isfile(path))
            self.assertIn("ANOM-1-EXIT", markdown)
            with self.assertRaises(ReporterError):
                generate_report(
                    SAMPLE,
                    reports_dir=tmp,
                    model="unused",
                    local_only=True,
                    force=False,
                )

    def test_gemini_unavailable_writes_fallback(self) -> None:
        payload = dict(SAMPLE)
        payload["anomalyId"] = "ANOM-fallback"
        with tempfile.TemporaryDirectory() as tmp:
            previous = os.environ.pop("GEMINI_API_KEY", None)
            try:
                path, markdown = generate_report(
                    payload,
                    reports_dir=tmp,
                    model="gemini-3.5-flash-lite",
                    local_only=False,
                    force=False,
                )
            finally:
                if previous is not None:
                    os.environ["GEMINI_API_KEY"] = previous
            self.assertTrue(os.path.isfile(path))
            self.assertIn("Gemini was not used", markdown)
            self.assertIn("ANOM-fallback", markdown)


class AgentLoopTests(unittest.TestCase):
    def test_stale_telemetry_writes_stop_and_limit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = os.path.join(tmp, "game_state_log.jsonl")
            cmd = os.path.join(tmp, "ai_command.txt")
            with open(log, "w", encoding="utf-8") as handle:
                handle.write(json.dumps({"playerX": 0.0, "playerY": 0.0, "seq": 1}) + "\n")
            sleeps = {"n": 0}

            def sleeper(_interval: float) -> None:
                sleeps["n"] += 1

            times = iter([0.0, 0.0, 10.0, 10.1])

            def clock() -> float:
                try:
                    return next(times)
                except StopIteration:
                    return 10.1

            agent = UtilityAgent(rng=__import__("random").Random(0), tie_breaker=0.0)
            run_loop(
                state_log_path=log,
                command_file_path=cmd,
                tick_interval=0.0,
                max_runtime=10.05,
                max_actions=None,
                agent=agent,
                sleeper=sleeper,
                clock=clock,
            )
            with open(cmd, encoding="utf-8") as handle:
                self.assertEqual(handle.read().strip(), "STOP")

    def test_bug_reports_normalization_and_missing_empty_handling(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            evidence_dir = os.path.join(tmp, "evidence")
            os.makedirs(evidence_dir)
            anomaly_log = os.path.join(tmp, "anomalies.jsonl")
            bug_reports = os.path.join(tmp, "bug_reports.jsonl")

            # Missing and empty bug_reports.jsonl return cleanly
            self.assertEqual(load_bug_reports(bug_reports), [])
            with open(bug_reports, "w", encoding="utf-8") as handle:
                handle.write("\n")
            self.assertEqual(load_bug_reports(bug_reports), [])

            # Existing run_01 record + live bug_reports.jsonl entries
            with open(anomaly_log, "w", encoding="utf-8") as handle:
                handle.write(json.dumps(SAMPLE) + "\n")
            with open(bug_reports, "w", encoding="utf-8") as handle:
                handle.write(json.dumps({
                    "bugType": "INVALID_EXIT_UNLOCK",
                    "description": "Exit unlocked while required objectives were incomplete.",
                    "timestamp": 0.0,
                    "playerX": 0.0,
                    "playerY": 0.0,
                    "hasKey": False,
                    "button1Pressed": False,
                    "button2Pressed": False,
                    "exitUnlocked": True,
                }) + "\n")
                handle.write(json.dumps({
                    "bugType": "BOUNDARY_VIOLATION",
                    "description": "Player entered an area that should be unreachable.",
                    "timestamp": 4.66,
                    "playerX": 2.1,
                    "playerY": 1.59,
                    "hasKey": False,
                    "button1Pressed": False,
                    "button2Pressed": False,
                    "exitUnlocked": True,
                }) + "\n")

            rc = anomaly_main([
                "--evidence-dir", evidence_dir,
                "--anomaly-log", anomaly_log,
                "--bug-reports", bug_reports,
            ])
            self.assertEqual(rc, 0)

            records = collect_evidence(
                evidence_dir=evidence_dir,
                anomaly_log=anomaly_log,
                bug_reports_log=bug_reports,
            )
            ids = {rec["anomalyId"] for rec in records}
            self.assertIn("ANOM-1-EXIT", ids)
            self.assertIn("ANOM-live-1-INVALID_EXIT_UNLOCK", ids)
            self.assertIn("ANOM-live-2-BOUNDARY_VIOLATION", ids)

            live_file = os.path.join(evidence_dir, "ANOM-live-2-BOUNDARY_VIOLATION.json")
            self.assertTrue(os.path.isfile(live_file))
            with open(live_file, encoding="utf-8") as handle:
                live_payload = json.load(handle)
            self.assertEqual(live_payload["ruleId"], "BOUNDARY_VIOLATION")
            self.assertEqual(live_payload["testRunId"], "live")
            self.assertEqual(live_payload["gameTime"], 4.66)
            self.assertEqual(live_payload["playerX"], 2.1)
            self.assertEqual(live_payload["playerY"], 1.59)
            self.assertEqual(len(live_payload["stateSnapshots"]), 1)


if __name__ == "__main__":
    unittest.main()
