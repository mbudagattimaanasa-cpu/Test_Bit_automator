import json
import os
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir)))

from command_bridge import SUPPORTED_COMMANDS, normalize_command, write_command
from jsonl_reader import telemetry_identity
from utility_agent import (
    LEVEL_01_OBJECTIVES,
    LEVEL_01_REGIONS,
    PLAYABLE_BOUNDS,
    UtilityAgent,
    get_nav_waypoint,
    infer_target,
    is_within_playable_bounds,
    proximity_score,
    quantize,
    run_agent,
    write_action,
)


class HeatmapTests(unittest.TestCase):
    def test_quantization_groups_jitter(self) -> None:
        self.assertEqual(quantize(1.01, 2.49, 0.5), quantize(1.49, 2.01, 0.5))
        self.assertNotEqual(quantize(1.49, 0.0, 0.5), quantize(1.50, 0.0, 0.5))

    def test_observe_increments_once_per_call(self) -> None:
        agent = UtilityAgent(cell_size=1.0, rng=__import__("random").Random(0))
        state = {"playerX": 0.2, "playerY": 0.2, "seq": 1}
        cell = agent.observe(state)
        self.assertEqual(agent.heatmap[cell], 1)
        agent.observe({"playerX": 0.8, "playerY": 0.1, "seq": 2})
        self.assertEqual(agent.heatmap[cell], 2)


class ScoringTests(unittest.TestCase):
    def test_only_supported_actions_scored(self) -> None:
        agent = UtilityAgent(rng=__import__("random").Random(1), tie_breaker=0.0)
        agent.observe({"playerX": 0.0, "playerY": 0.0, "seq": 1})
        scores = agent.score_actions({"playerX": 0.0, "playerY": 0.0})
        self.assertEqual(set(scores), set(SUPPORTED_COMMANDS))

    def test_visit_penalty_prefers_unvisited(self) -> None:
        agent = UtilityAgent(
            weights={"w1": 1.0, "w2": 0.0, "w3": 1.0},
            cell_size=1.0,
            step_size=1.0,
            tie_breaker=0.0,
            rng=__import__("random").Random(0),
        )
        for seq in range(8):
            agent.observe({"playerX": 1.0, "playerY": 0.0, "seq": seq})
        agent.player_x = 0.0
        agent.player_y = 0.0
        scores = agent.score_actions({"playerX": 0.0, "playerY": 0.0})
        self.assertGreater(scores["MOVE_LEFT"], scores["MOVE_RIGHT"])

    def test_proximity_uses_key_when_present(self) -> None:
        state = {"hasKey": False, "keyX": 10.0, "keyY": 0.0, "keyPresent": True}
        self.assertEqual(infer_target(state), (10.0, 0.0))
        toward = proximity_score(9.0, 0.0, infer_target(state))
        away = proximity_score(-9.0, 0.0, infer_target(state))
        self.assertGreater(toward, away)

    def test_neutral_proximity_without_target(self) -> None:
        self.assertIsNone(infer_target({"playerX": 0, "playerY": 0}))
        self.assertEqual(proximity_score(1, 1, None), 0.0)

    def test_select_emits_supported_command(self) -> None:
        agent = UtilityAgent(rng=__import__("random").Random(3))
        agent.observe({"playerX": 0.0, "playerY": 0.0, "seq": 1})
        action, _scores = agent.select_action({"playerX": 0.0, "playerY": 0.0, "hasKey": False})
        self.assertIn(action, SUPPORTED_COMMANDS)


class CommandWriteTests(unittest.TestCase):
    def test_rejects_invalid_and_writes_supported(self) -> None:
        self.assertIsNone(normalize_command("JUMP"))
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "ai_command.txt")
            written = write_command(path, "move_right")
            self.assertEqual(written, "MOVE_RIGHT")
            with open(path, encoding="utf-8") as handle:
                self.assertEqual(handle.read().strip(), "MOVE_RIGHT")
            with self.assertRaises(ValueError):
                write_command(path, "DASH")
            self.assertEqual([f for f in os.listdir(tmp) if f.endswith(".tmp")], [])

    def test_write_command_retries_on_permission_error_and_cleans_tmp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "ai_command.txt")
            real_replace = os.replace
            calls = {"n": 0}

            def flaky_replace(src: str, dst: str) -> None:
                calls["n"] += 1
                if calls["n"] <= 2:
                    raise PermissionError("locked by reader")
                real_replace(src, dst)

            with patch("command_bridge.os.replace", side_effect=flaky_replace), patch("command_bridge.time.sleep"):
                written = write_command(path, "MOVE_LEFT")
            self.assertEqual(written, "MOVE_LEFT")
            self.assertEqual(calls["n"], 3)
            with open(path, encoding="utf-8") as handle:
                self.assertEqual(handle.read().strip(), "MOVE_LEFT")
            self.assertEqual([f for f in os.listdir(tmp) if f.endswith(".tmp")], [])

            with patch("command_bridge.os.replace", side_effect=PermissionError("always locked")), patch("command_bridge.time.sleep"):
                with self.assertRaises(PermissionError):
                    write_command(path, "MOVE_RIGHT")
            self.assertEqual([f for f in os.listdir(tmp) if f.endswith(".tmp")], [])

    def test_utility_agent_write_action_delegates_to_command_bridge(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"GAME_TEST_BRIDGE_DIR": tmp}):
                real_replace = os.replace
                calls = {"n": 0}

                def flaky_replace(src: str, dst: str) -> None:
                    calls["n"] += 1
                    if calls["n"] == 1:
                        raise PermissionError("transient lock")
                    real_replace(src, dst)

                with patch("command_bridge.os.replace", side_effect=flaky_replace), patch("command_bridge.time.sleep"):
                    write_action(None, "move_up")

                expected = os.path.join(tmp, "ai_command.txt")
                self.assertEqual(calls["n"], 2)
                self.assertTrue(os.path.isfile(expected))
                with open(expected, encoding="utf-8") as handle:
                    self.assertEqual(handle.read().strip(), "MOVE_UP")
                self.assertEqual([f for f in os.listdir(tmp) if f.endswith(".tmp")], [])

    def test_identity_ignores_reread_same_seq(self) -> None:
        a = {"playerX": 1.0, "playerY": 1.0, "seq": 4, "testRunId": "r"}
        b = {"playerX": 9.0, "playerY": 9.0, "seq": 4, "testRunId": "r"}
        self.assertEqual(telemetry_identity(a), telemetry_identity(b))


class WeightHotReloadTests(unittest.TestCase):
    def test_reload_weights_if_changed_and_corrupt_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            weights_path = os.path.join(tmp, "weights.json")
            with patch.dict(os.environ, {"GAME_TEST_EVIDENCE_DIR": tmp}):
                agent = UtilityAgent(weights={"w1": 1.0, "w2": 0.5, "w3": 0.8})

                # Missing file retains initial weights
                self.assertFalse(agent.reload_weights_if_changed())
                self.assertEqual((agent.w1, agent.w2, agent.w3), (1.0, 0.5, 0.8))

                # Valid weights file updates weights on first read, skips when mtime unchanged
                with open(weights_path, "w", encoding="utf-8") as handle:
                    json.dump({"w1_Novelty": 1.6, "w2_Proximity": 0.25, "w3_VisitPenalty": 0.4}, handle)
                self.assertTrue(agent.reload_weights_if_changed())
                self.assertEqual((agent.w1, agent.w2, agent.w3), (1.6, 0.25, 0.4))
                self.assertFalse(agent.reload_weights_if_changed())

                # Corrupt JSON with newer mtime retains current valid weights
                with open(weights_path, "w", encoding="utf-8") as handle:
                    handle.write("{corrupt json")
                future_ts = time.time() + 2.0
                os.utime(weights_path, (future_ts, future_ts))
                self.assertFalse(agent.reload_weights_if_changed())
                self.assertEqual((agent.w1, agent.w2, agent.w3), (1.6, 0.25, 0.4))

                # score_actions triggers reload when file is updated
                with open(weights_path, "w", encoding="utf-8") as handle:
                    json.dump({"w1_Novelty": 0.9, "w2_Proximity": 1.1, "w3_VisitPenalty": 0.3}, handle)
                future_ts2 = future_ts + 2.0
                os.utime(weights_path, (future_ts2, future_ts2))
                agent.score_actions({"playerX": 0.0, "playerY": 0.0})
                self.assertEqual((agent.w1, agent.w2, agent.w3), (0.9, 1.1, 0.3))


class BoundaryRecoveryTests(unittest.TestCase):
    def test_void_corners_out_of_bounds_and_interiors_in_bounds(self) -> None:
        self.assertEqual(len(LEVEL_01_REGIONS), 9)
        # Void corners outside the '+'-shaped layout
        self.assertFalse(is_within_playable_bounds(0.0, 10.0))
        self.assertFalse(is_within_playable_bounds(25.0, -10.0))
        # Interior points across rooms and corridors
        for pt in ((0.0, 0.0), (8.0, 0.0), (14.5, 0.0), (13.0, 11.0), (13.0, -10.0), (29.0, 0.0)):
            self.assertTrue(is_within_playable_bounds(*pt))

    def test_unprobed_outer_wall_not_preblocked_and_void_breach_recovers(self) -> None:
        agent = UtilityAgent(cell_size=0.5, step_size=0.5, tie_breaker=0.0, rng=__import__("random").Random(7))

        # At outer wall boundary (-4.0, 0.0), unprobed MOVE_LEFT is NOT pre-blocked before any breach
        edge_state = {"playerX": -4.0, "playerY": 0.0, "seq": 1}
        agent.observe(edge_state)
        edge_scores = agent.score_actions(edge_state)
        self.assertNotEqual(edge_scores["MOVE_LEFT"], -float("inf"))

        # In-bounds observation in start room sets last_safe_pos
        agent.observe({"playerX": 0.0, "playerY": 2.0, "seq": 2})
        self.assertEqual(agent.last_safe_pos, (0.0, 2.0))
        self.assertFalse(agent.boundary_recovering)

        # Void-corner breach at (0.0, 10.0) triggers immediate recovery back toward (0.0, 2.0)
        oob_state = {"playerX": 0.0, "playerY": 10.0, "seq": 3}
        agent.observe(oob_state)
        self.assertTrue(agent.boundary_recovering)
        action, _ = agent.select_action(oob_state)
        self.assertEqual(action, "MOVE_DOWN")

        # Returning inside bounds marks (0.0, 10.0) handled
        agent.observe({"playerX": 0.0, "playerY": 2.0, "seq": 4})
        self.assertFalse(agent.boundary_recovering)
        self.assertIn(quantize(0.0, 10.0, 0.5), agent.handled_boundary_cells)

        # Simulate standing directly below a handled breach cell at (0.0, 2.0) if (0.0, 2.5) was breached
        breach_cell = quantize(0.0, 2.5, 0.5)
        agent.handled_boundary_cells.add(breach_cell)
        next_action, next_scores = agent.select_action({"playerX": 0.0, "playerY": 2.0, "seq": 6})
        self.assertNotEqual(next_action, "MOVE_UP")
        self.assertEqual(next_scores["MOVE_UP"], -float("inf"))

    def test_nearest_unvisited_region_steering_and_all_9_regions_tracked(self) -> None:
        agent = UtilityAgent(cell_size=0.5, step_size=0.5, tie_breaker=0.0, rng=__import__("random").Random(11))

        # Mark all regions except start_room and corridor_a visited, then observe at hub (14.5, 0.0)
        for name in LEVEL_01_REGIONS:
            if name not in ("start_room", "corridor_a"):
                agent.visited_regions.add(name)
        hub_state = {"playerX": 14.5, "playerY": 0.0, "seq": 1}
        agent.observe(hub_state)
        self.assertIn("hub", agent.visited_regions)

        # Without an objective target, nearest unvisited region is corridor_a (west -> MOVE_LEFT)
        action, _ = agent.select_action(hub_state)
        self.assertEqual(action, "MOVE_LEFT")

        # Observing a point inside each of the 9 regions tracks 9/9 visited_regions
        fresh = UtilityAgent()
        for seq, (x, y) in enumerate(
            (
                (0.0, 0.0),      # start_room
                (8.0, 0.0),      # corridor_a
                (14.5, 0.0),     # hub
                (14.5, 5.0),     # corridor_b
                (13.0, 11.0),    # key_room
                (14.5, -5.0),    # corridor_c
                (13.0, -10.0),   # button_room
                (21.0, 0.0),     # corridor_d
                (29.0, 0.0),     # exit_chamber
            ),
            start=1,
        ):
            fresh.observe({"playerX": x, "playerY": y, "seq": seq})
        self.assertEqual(set(fresh.visited_regions), set(LEVEL_01_REGIONS))

    def test_append_live_telemetry_uses_dynamic_evidence_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"GAME_TEST_EVIDENCE_DIR": tmp}):
                agent = UtilityAgent()
                state = {
                    "seq": 7,
                    "playerX": 2.5,
                    "playerY": -1.0,
                    "gameTime": 1.75,
                    "hasKey": True,
                    "button1Pressed": False,
                    "button2Pressed": False,
                    "exitUnlocked": False,
                }
                agent.append_live_telemetry(state, "MOVE_RIGHT")
                expected_file = os.path.join(tmp, "live_telemetry.json")
                self.assertTrue(os.path.isfile(expected_file))
                with open(expected_file, encoding="utf-8") as handle:
                    lines = [line.strip() for line in handle if line.strip()]
                self.assertEqual(len(lines), 1)
                entry = json.loads(lines[0])
                self.assertEqual(entry["seq"], 7)
                self.assertEqual(entry["command"], "MOVE_RIGHT")
                self.assertEqual((entry["playerX"], entry["playerY"]), (2.5, -1.0))
                self.assertTrue(entry["ruleChecks"]["hasKey"])

    def test_stationary_move_up_stall_switches_direction(self) -> None:
        agent = UtilityAgent(cell_size=0.5, step_size=0.5, tie_breaker=0.0, rng=__import__("random").Random(5))
        stalled_state = {
            "seq": 1,
            "playerX": -1.2,
            "playerY": -1.6,
            "hasKey": False,
            "keyX": 13.0,
            "keyY": 11.0,
            "keyPresent": True,
        }
        # Feed 3 consecutive stationary ticks after issuing MOVE_UP
        for seq in (1, 2, 3):
            stalled_state["seq"] = seq
            agent.observe(stalled_state)
            agent.last_sent_action = "MOVE_UP"
            agent.last_sent_cell = quantize(-1.2, -1.6, 0.5)

        stalled_state["seq"] = 4
        agent.observe(stalled_state)
        action, scores = agent.select_action(stalled_state)
        self.assertNotEqual(action, "MOVE_UP")
        self.assertEqual(scores["MOVE_UP"], -float("inf"))

    def test_start_room_steers_toward_corridor_a_when_key_is_objective(self) -> None:
        agent = UtilityAgent(cell_size=0.5, step_size=0.5, tie_breaker=0.0, rng=__import__("random").Random(5))
        start_state = {
            "seq": 1,
            "playerX": -1.2,
            "playerY": -1.6,
            "hasKey": False,
            "keyX": 13.0,
            "keyY": 11.0,
            "keyPresent": True,
        }
        agent.observe(start_state)
        action, _ = agent.select_action(start_state)
        self.assertEqual(action, "MOVE_RIGHT")

    def test_stationary_at_1_1_1_6_never_repeats_move_up_and_steers_to_corridor_a(self) -> None:
        for has_key in (False, True):
            agent = UtilityAgent(cell_size=0.5, step_size=0.5, tie_breaker=0.0, rng=__import__("random").Random(5))
            state = {
                "seq": 1,
                "playerX": 1.1,
                "playerY": 1.6,
                "hasKey": has_key,
                "keyX": 13.0,
                "keyY": 11.0,
                "keyPresent": not has_key,
                "button1Pressed": False,
                "button1X": 16.0,
                "button1Y": 11.0,
                "button2Pressed": False,
                "button2X": 13.0,
                "button2Y": -10.0,
                "exitX": 29.0,
                "exitY": 0.0,
            }

            # From (1.1, 1.6) inside start_room with eastbound target, steer toward corridor_a doorway (not MOVE_UP)
            agent.observe(state)
            first_action, _ = agent.select_action(state)
            self.assertIn(first_action, ("MOVE_RIGHT", "MOVE_DOWN"))

            # Reproduce 6 consecutive stationary ticks starting with MOVE_UP (even if all moves were previously blocked)
            cell = quantize(1.1, 1.6, 0.5)
            for a in ("MOVE_UP", "MOVE_DOWN", "MOVE_LEFT", "MOVE_RIGHT"):
                agent.blocked[(cell, a)] = True
            agent.last_sent_action = "MOVE_UP"
            agent.last_sent_cell = cell

            # After 2 stationary ticks on MOVE_UP, MOVE_UP is blocked (-inf) and switched away from
            state["seq"] = 2
            agent.observe(state)
            agent.last_sent_action = "MOVE_UP"
            agent.last_sent_cell = cell
            state["seq"] = 3
            agent.observe(state)
            act, scores = agent.select_action(state)
            self.assertNotEqual(act, "MOVE_UP")
            self.assertEqual(scores["MOVE_UP"], -float("inf"))

            # Across 4 more consecutive stationary ticks (6 total), never repeat the immediately stalled direction
            prev_act = act
            seen_actions = {act}
            for seq in range(4, 8):
                state["seq"] = seq
                agent.observe(state)
                act, _ = agent.select_action(state)
                self.assertNotEqual(act, prev_act)
                seen_actions.add(act)
                prev_act = act
            self.assertGreaterEqual(len(seen_actions), 3)

    def test_live_bridge_schema_without_seq_triggers_observe_heatmap_and_east_routing(self) -> None:
        # Exact bridge/game_state_log.jsonl schema: timestamp, no seq, no keyX/button1X/exitX
        s_key = {
            "timestamp": 221.43,
            "playerX": 1.1,
            "playerY": 1.6,
            "velocityX": 0.0,
            "velocityY": 0.0,
            "hasKey": False,
            "button1Pressed": False,
            "button2Pressed": False,
            "exitUnlocked": False,
            "aiControlEnabled": True,
            "hudShowsKeyCollected": False,
        }
        self.assertEqual(infer_target(s_key), LEVEL_01_OBJECTIVES["key"])
        self.assertEqual(infer_target({**s_key, "hasKey": True}), LEVEL_01_OBJECTIVES["button1"])
        self.assertEqual(
            infer_target({**s_key, "hasKey": True, "button1Pressed": True}),
            LEVEL_01_OBJECTIVES["button2"],
        )
        self.assertEqual(
            infer_target({**s_key, "hasKey": True, "button1Pressed": True, "button2Pressed": True}),
            LEVEL_01_OBJECTIVES["exit"],
        )

        # Agent in start_room with bridge schema steers east toward corridor_a (not (0, 0))
        agent = UtilityAgent(cell_size=0.5, step_size=0.5, tie_breaker=0.0, rng=__import__("random").Random(1))
        agent.observe(s_key)
        action, _ = agent.select_action(s_key)
        self.assertEqual(action, "MOVE_RIGHT")

        # run_agent with timestamp-only game_state_log.jsonl triggers observe(), heatmap, and incrementing seq
        with tempfile.TemporaryDirectory() as tmp:
            state_log = os.path.join(tmp, "game_state_log.jsonl")
            cmd_file = os.path.join(tmp, "ai_command.txt")
            traj_file = os.path.join(tmp, "traj.jsonl")
            with open(state_log, "w", encoding="utf-8") as handle:
                handle.write(json.dumps(s_key) + "\n")
            with patch.dict(os.environ, {"GAME_TEST_EVIDENCE_DIR": tmp}):
                run_agent(
                    state_log=state_log,
                    command_file=cmd_file,
                    tick_interval=0.0,
                    max_actions=2,
                    trajectory_path=traj_file,
                )
                with open(os.path.join(tmp, "heatmap_latest.json"), encoding="utf-8") as hm_f:
                    hm = json.load(hm_f)
                self.assertGreater(hm["total_cells"], 0)
                with open(os.path.join(tmp, "live_telemetry.json"), encoding="utf-8") as tel_f:
                    tel_lines = [json.loads(line) for line in tel_f if line.strip()]
                self.assertGreaterEqual(len(tel_lines), 1)
                self.assertGreater(tel_lines[0]["seq"], 0)

    def test_dump_heatmap_uses_dynamic_evidence_dir_and_schema(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"GAME_TEST_EVIDENCE_DIR": tmp}):
                agent = UtilityAgent(cell_size=0.5, step_size=0.5)
                agent.observe({"playerX": 0.2, "playerY": 0.2, "seq": 1})
                agent.observe({"playerX": 0.2, "playerY": 0.2, "seq": 2})
                agent.observe({"playerX": 1.2, "playerY": 0.2, "seq": 3})
                agent.dump_heatmap()

                expected_file = os.path.join(tmp, "heatmap_latest.json")
                self.assertTrue(os.path.isfile(expected_file))
                with open(expected_file, encoding="utf-8") as handle:
                    payload = json.load(handle)

                self.assertEqual(payload["cell_size"], 0.5)
                self.assertEqual(payload["total_cells"], 2)
                self.assertEqual(len(payload["cells"]), 2)
                total_visits = sum(cell["visits"] for cell in payload["cells"])
                self.assertEqual(total_visits, 3)
                for cell in payload["cells"]:
                    self.assertTrue({"cell_x", "cell_y", "world_x", "world_y", "visits"} <= set(cell))

    def test_objective_progression_advances_past_key_pickup_and_button_bugs(self) -> None:
        agent = UtilityAgent(cell_size=0.5, step_size=0.5, tie_breaker=0.0, rng=__import__("random").Random(3))
        base = {
            "timestamp": 100.0,
            "hasKey": False,
            "button1Pressed": False,
            "button2Pressed": False,
            "exitUnlocked": False,
            "hudShowsKeyCollected": False,
        }

        # Reach KEY_01 (13.0, 11.0) with hasKey=False -> advances to BUTTON_1 (16.0, 11.0)
        s_key = {**base, "timestamp": 101.0, "playerX": 13.0, "playerY": 11.0}
        agent.observe(s_key)
        self.assertIn("key", agent.attempted_objectives)
        self.assertEqual(infer_target(s_key, agent.attempted_objectives), LEVEL_01_OBJECTIVES["button1"])
        act1, _ = agent.select_action(s_key)
        self.assertEqual(act1, "MOVE_RIGHT")

        # Reach BUTTON_1 (16.0, 11.0) with button1Pressed=False -> advances to BUTTON_2 (13.0, -10.0)
        s_b1 = {**base, "timestamp": 102.0, "playerX": 16.0, "playerY": 11.0}
        agent.last_action = "STOP"
        agent.observe(s_b1)
        self.assertIn("button1", agent.attempted_objectives)
        self.assertEqual(infer_target(s_b1, agent.attempted_objectives), LEVEL_01_OBJECTIVES["button2"])
        act2, _ = agent.select_action(s_b1)
        self.assertEqual(act2, "MOVE_LEFT")  # Route out of key_room via (14.5, 11.0) -> hub -> button_room

        # Reach BUTTON_2 (13.0, -10.0) with button2Pressed=False -> advances to EXIT_01 (29.0, 0.0)
        s_b2 = {**base, "timestamp": 103.0, "playerX": 13.0, "playerY": -10.0}
        agent.last_action = "STOP"
        agent.observe(s_b2)
        self.assertIn("button2", agent.attempted_objectives)
        self.assertEqual(infer_target(s_b2, agent.attempted_objectives), LEVEL_01_OBJECTIVES["exit"])
        act3, _ = agent.select_action(s_b2)
        self.assertEqual(act3, "MOVE_RIGHT")  # Route out of button_room via (14.5, -10.0) -> hub -> exit_chamber

    def test_run_agent_never_repeats_move_up_after_2_stationary_ticks_at_13_7_9_4(self) -> None:
        stalled_state = {
            "timestamp": 460.81,
            "playerX": 13.665,
            "playerY": 9.415,
            "velocityX": 0.0,
            "velocityY": 0.0,
            "hasKey": False,
            "button1Pressed": False,
            "button2Pressed": False,
            "exitUnlocked": False,
            "hudShowsKeyCollected": False,
        }
        with tempfile.TemporaryDirectory() as tmp:
            state_log = os.path.join(tmp, "game_state_log.jsonl")
            cmd_file = os.path.join(tmp, "ai_command.txt")
            traj_file = os.path.join(tmp, "traj.jsonl")
            with open(state_log, "w", encoding="utf-8") as handle:
                handle.write(json.dumps(stalled_state) + "\n")
            with patch.dict(os.environ, {"GAME_TEST_EVIDENCE_DIR": tmp}):
                run_agent(
                    state_log=state_log,
                    command_file=cmd_file,
                    tick_interval=0.0,
                    max_actions=6,
                    trajectory_path=traj_file,
                )
                with open(os.path.join(tmp, "live_telemetry.json"), encoding="utf-8") as tel_f:
                    commands = [json.loads(line)["command"] for line in tel_f if line.strip()]
            self.assertEqual(len(commands), 6)
            # After at most 2 stationary ticks, MOVE_UP is not repeated consecutively
            for idx in range(2, len(commands)):
                self.assertNotEqual(commands[idx], commands[idx - 1])

    def test_run_agent_emits_stop_when_all_9_regions_visited_and_at_exit_door(self) -> None:
        region_points = (
            (0.0, 0.0),      # start_room
            (8.0, 0.0),      # corridor_a
            (14.5, 0.0),     # hub
            (14.5, 5.0),     # corridor_b
            (13.0, 11.0),    # key_room
            (14.5, -5.0),    # corridor_c
            (13.0, -10.0),   # button_room
            (21.0, 0.0),     # corridor_d
            (25.2, 0.0),     # exit_chamber (all 9 regions visited, x >= 24.5)
        )
        with tempfile.TemporaryDirectory() as tmp:
            state_log = os.path.join(tmp, "game_state_log.jsonl")
            cmd_file = os.path.join(tmp, "ai_command.txt")
            traj_file = os.path.join(tmp, "traj.jsonl")
            states = [
                {
                    "timestamp": 100.0 + idx,
                    "playerX": px,
                    "playerY": py,
                    "hasKey": False,
                    "button1Pressed": False,
                    "button2Pressed": False,
                    "exitUnlocked": False,
                }
                for idx, (px, py) in enumerate(region_points)
            ]
            states_iter = iter(states)
            last_state = states[-1]

            def _next_state(_path: str = state_log) -> dict:
                return next(states_iter, last_state)

            with patch.dict(os.environ, {"GAME_TEST_EVIDENCE_DIR": tmp}):
                with patch("utility_agent.read_state", side_effect=_next_state):
                    run_agent(
                        state_log=state_log,
                        command_file=cmd_file,
                        tick_interval=0.0,
                        max_actions=20,
                        trajectory_path=traj_file,
                    )
                with open(cmd_file, encoding="utf-8") as cf:
                    self.assertEqual(cf.read().strip(), "STOP")

    def test_replay_12_335_wall_jitter_breaks_move_up_and_routes_south_to_button_room(self) -> None:
        agent = UtilityAgent(cell_size=0.5, step_size=0.5, tie_breaker=0.0, rng=__import__("random").Random(1))
        # Exact raw coordinates from bridge/game_state_log.jsonl (47.70..49.50) + sub-cell physics jitter
        raw_frames = [
            (47.704368591308597, 12.335001945495606, 12.335001945495606),
            (47.95567321777344, 12.341001945495606, 12.329001945495606),
            (48.205810546875, 12.335001945495606, 12.335001945495606),
            (48.47061538696289, 12.339001945495606, 12.331001945495606),
            (48.7208251953125, 12.335001945495606, 12.335001945495606),
        ]
        # Force MOVE_UP as the initial stalled direction
        agent.last_sent_action = "MOVE_UP"
        agent.last_sent_cell = quantize(12.335001945495606, 12.335001945495606, 0.5)
        actions_seen: list[str] = []
        for ts, px, py in raw_frames:
            st = {
                "timestamp": ts,
                "playerX": px,
                "playerY": py,
                "velocityX": 0.0,
                "velocityY": 0.0,
                "hasKey": False,
                "button1Pressed": False,
                "button2Pressed": False,
                "exitUnlocked": False,
                "hudShowsKeyCollected": True,
            }
            agent.observe(st)
            act, _ = agent.select_action(st)
            actions_seen.append(act)

        # Breaks off MOVE_UP within 2-3 ticks and marks key attempted
        self.assertNotIn("MOVE_UP", actions_seen[:3])
        self.assertIn("key", agent.attempted_objectives)

        # After reaching BUTTON_1 (16.0, 11.0), agent routes south out of key_room toward button_room
        b1_state = {
            "timestamp": 50.0,
            "playerX": 16.0,
            "playerY": 11.0,
            "hasKey": False,
            "button1Pressed": False,
            "button2Pressed": False,
            "exitUnlocked": False,
            "hudShowsKeyCollected": True,
        }
        agent.last_action = "STOP"
        agent.observe(b1_state)
        self.assertIn("button1", agent.attempted_objectives)
        self.assertEqual(get_nav_waypoint(14.5, 11.0, infer_target(b1_state, agent.attempted_objectives)), (14.5, 0.0))
        south_state = {**b1_state, "timestamp": 51.0, "playerX": 14.5, "playerY": 11.0}
        agent.last_action = "STOP"
        agent.observe(south_state)
        south_act, _ = agent.select_action(south_state)
        self.assertEqual(south_act, "MOVE_DOWN")

    def test_run_agent_stops_at_locked_exit_door_24_3_after_8_non_exit_regions(self) -> None:
        region_points = (
            (0.0, 0.0),      # start_room
            (8.0, 0.0),      # corridor_a
            (14.5, 0.0),     # hub
            (14.5, 5.0),     # corridor_b
            (13.0, 11.0),    # key_room
            (14.5, -5.0),    # corridor_c
            (13.0, -10.0),   # button_room
            (21.0, 0.0),     # corridor_d
            (24.3, -0.0),    # locked exit door (not in exit_chamber, x < 24.5)
        )
        with tempfile.TemporaryDirectory() as tmp:
            state_log = os.path.join(tmp, "game_state_log.jsonl")
            cmd_file = os.path.join(tmp, "ai_command.txt")
            traj_file = os.path.join(tmp, "traj.jsonl")
            states = [
                {
                    "timestamp": 200.0 + idx,
                    "playerX": px,
                    "playerY": py,
                    "hasKey": False,
                    "button1Pressed": False,
                    "button2Pressed": False,
                    "exitUnlocked": False,
                }
                for idx, (px, py) in enumerate(region_points)
            ]
            states_iter = iter(states)
            last_state = states[-1]

            def _next_state(_path: str = state_log) -> dict:
                return next(states_iter, last_state)

            with patch.dict(os.environ, {"GAME_TEST_EVIDENCE_DIR": tmp}):
                with patch("utility_agent.read_state", side_effect=_next_state):
                    run_agent(
                        state_log=state_log,
                        command_file=cmd_file,
                        tick_interval=0.0,
                        max_actions=20,
                        trajectory_path=traj_file,
                    )
                with open(cmd_file, encoding="utf-8") as cf:
                    self.assertEqual(cf.read().strip(), "STOP")
                with open(os.path.join(tmp, "live_telemetry.json"), encoding="utf-8") as tel_f:
                    tel_lines = [json.loads(line) for line in tel_f if line.strip()]
                self.assertEqual(len(tel_lines), len(region_points))

    def test_run_agent_uses_fast_tick_and_objective_weights_without_changing_defaults(self) -> None:
        import inspect

        default_agent = UtilityAgent()
        self.assertEqual((default_agent.w1, default_agent.w2, default_agent.w3), (1.0, 0.5, 0.8))
        self.assertEqual(inspect.signature(run_agent).parameters["tick_interval"].default, 0.08)

        created_weights: list[tuple[float, float, float]] = []
        orig_cls = UtilityAgent

        def _capture_agent(*args, **kwargs):
            inst = orig_cls(*args, **kwargs)
            created_weights.append((inst.w1, inst.w2, inst.w3))
            return inst

        sleep_calls: list[float] = []
        with tempfile.TemporaryDirectory() as tmp:
            state_log = os.path.join(tmp, "game_state_log.jsonl")
            cmd_file = os.path.join(tmp, "ai_command.txt")
            traj_file = os.path.join(tmp, "traj.jsonl")
            with open(state_log, "w", encoding="utf-8") as handle:
                handle.write(json.dumps({
                    "timestamp": 1.0,
                    "playerX": 0.0,
                    "playerY": 0.0,
                    "hasKey": False,
                    "button1Pressed": False,
                    "button2Pressed": False,
                    "exitUnlocked": True,
                }) + "\n")
            with patch.dict(os.environ, {"GAME_TEST_EVIDENCE_DIR": tmp}):
                with patch("utility_agent.UtilityAgent", side_effect=_capture_agent):
                    with patch("utility_agent.time.sleep", side_effect=lambda s: sleep_calls.append(s)):
                        run_agent(
                            state_log=state_log,
                            command_file=cmd_file,
                            tick_interval=0.25,
                            max_actions=1,
                            trajectory_path=traj_file,
                        )
        self.assertEqual(created_weights, [(0.6, 2.5, 0.4)])
        self.assertTrue(sleep_calls and all(s <= 0.08 for s in sleep_calls))

    def test_run_agent_skips_redundant_polls_under_0_75s_and_recovers_at_0_75s(self) -> None:
        # Advance monotonic clock in 0.1s increments while identity stays unchanged at (0, 0)
        clock_ticks = iter([0.0, 0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 0.9, 1.0])
        last_t = 1.0

        def _fake_monotonic() -> float:
            nonlocal last_t
            last_t = next(clock_ticks, last_t + 0.25)
            return last_t

        with tempfile.TemporaryDirectory() as tmp:
            state_log = os.path.join(tmp, "game_state_log.jsonl")
            cmd_file = os.path.join(tmp, "ai_command.txt")
            traj_file = os.path.join(tmp, "traj.jsonl")
            with open(state_log, "w", encoding="utf-8") as handle:
                handle.write(json.dumps({
                    "timestamp": 10.0,
                    "playerX": 5.0,
                    "playerY": 0.0,
                    "hasKey": False,
                    "button1Pressed": False,
                    "button2Pressed": False,
                    "exitUnlocked": False,
                }) + "\n")
            with patch.dict(os.environ, {"GAME_TEST_EVIDENCE_DIR": tmp}):
                with patch("utility_agent.time.monotonic", side_effect=_fake_monotonic):
                    with patch("utility_agent.time.sleep"):
                        run_agent(
                            state_log=state_log,
                            command_file=cmd_file,
                            tick_interval=0.08,
                            max_actions=2,
                            trajectory_path=traj_file,
                        )
                with open(os.path.join(tmp, "live_telemetry.json"), encoding="utf-8") as tel_f:
                    tel_lines = [json.loads(line) for line in tel_f if line.strip()]
            # Only 2 commands emitted: initial frame at t=0.0 and stationary fallback at t=0.8 (>= 0.75s)
            self.assertEqual(len(tel_lines), 2)



if __name__ == "__main__":
    unittest.main()
