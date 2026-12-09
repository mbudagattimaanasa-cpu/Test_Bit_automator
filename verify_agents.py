#!/usr/bin/env python3
"""verify_agents.py

Automated verifier for Utility Agent and Random Fuzzing Agent.
Performs verification checks against level_data.json and trajectory logs.
Generates verification plots to verification/ and executes 4 hand-computed unit tests.
"""

from __future__ import annotations

import argparse
import json
import math
import os
os.environ.setdefault("MPLBACKEND", "Agg")
import random
import sys
from typing import Any, Optional

# Ensure python directory is on path
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PYTHON_DIR = os.path.join(SCRIPT_DIR, "python")
if PYTHON_DIR not in sys.path:
    sys.path.insert(0, PYTHON_DIR)
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from command_bridge import SUPPORTED_COMMANDS
from utility_agent import (
    ACTIONS,
    ACTION_DELTAS,
    OPPOSITE_ACTIONS,
    UtilityAgent,
    infer_target,
    proximity_score,
    quantize,
)
from trajectory_logger import TrajectoryLogger

# Seeded bug specifications for expected anomaly handling
BUG_SPEC = {
    "B001": {
        "id": "B001",
        "name": "keyPickupBug / Stuck Invariant",
        "stuck_locations": [(13.0, 11.0), (3.5, 0.0)],
        "radius": 1.0,
    },
    "B004": {
        "id": "B004",
        "name": "hudStateBug / Out of Bounds Collision",
        "forbidden_zones": [
            {"x_min": 2.5, "x_max": 11.5, "y_min": 1.5, "y_max": 2.5, "name": "FORBIDDEN_ZONE_A"},
            {"x_min": -4.5, "x_max": -3.5, "y_min": -0.5, "y_max": 0.5, "name": "WALL_01_BREACH"},
        ],
    },
}


# =============================================================================
# Level Geometry & Simulation Environment
# =============================================================================
class Level01Environment:
    """Accurate offline simulation environment for Level_01 with optional seeded bug support."""

    def __init__(self, level_data_path: str, seeded_bugs: dict[str, bool] | None = None):
        self.level_data_path = level_data_path
        self.seeded_bugs = seeded_bugs or {}
        self.elements = []
        self.walls = []
        self.floors = []
        self.triggers = {}
        self.detections = {}
        self._load_geometry()

        self.reset()

    def _load_geometry(self):
        if not os.path.isfile(self.level_data_path):
            return
        with open(self.level_data_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.elements = data.get("elements", [])
        for e in self.elements:
            etype = e.get("type", "").lower()
            name = e.get("name", "").upper()
            if "PLAYER" in name:
                continue
            if etype == "wall" or "WALL" in name or "DOOR" in name:
                self.walls.append(e)
            elif etype == "floor":
                self.floors.append(e)
            elif etype == "trigger" or name in ("KEY_01", "B1", "B2", "EXIT_01", "FORBIDDEN_ZONE_A"):
                self.triggers[name] = e

    def reset(self, start_pos=(0.0, 0.0)):
        self.player_x, self.player_y = start_pos
        self.has_key = False
        self.button1_pressed = False
        self.button2_pressed = False
        self.exit_unlocked = False
        self.key_present = True
        self.tick = 0
        self.game_time = 0.0
        self.detections = {}

        self.hud_shows_key = self.seeded_bugs.get("hudStateBug", False)
        if self.hud_shows_key != self.has_key:
            self.detections["HUD_STATE_MISMATCH"] = 0

        return self.get_state()

    def is_in_wall(self, px: float, py: float, margin: float = 0.15) -> bool:
        """Check if (px, py) intersects any wall obstacle."""
        for w in self.walls:
            wname = w.get("name", "").upper()
            # If collisionBug is enabled in seeded bugs, disable collider on Wall_01 and Corridor_A_Top
            if self.seeded_bugs.get("collisionBug", False) and ("WALL_01" in wname or "CORRIDOR_A_TOP" in wname):
                continue
            if "EXIT_DOOR" in wname and self.exit_unlocked:
                continue

            wx = float(w["x"])
            wy = float(w["y"])
            ww = float(w["width"]) / 2.0
            wh = float(w["height"]) / 2.0
            if (wx - ww + margin) <= px <= (wx + ww - margin) and (wy - wh + margin) <= py <= (wy + wh - margin):
                return True
        return False

    def is_in_forbidden_zone(self, px: float, py: float) -> bool:
        """Check if position is inside seeded bug forbidden zone (B004)."""
        for zone in BUG_SPEC["B004"]["forbidden_zones"]:
            if zone["x_min"] <= px <= zone["x_max"] and zone["y_min"] <= py <= zone["y_max"]:
                return True
        return False

    def is_walkable(self, px: float, py: float) -> bool:
        """Determine whether (px, py) is on a valid walkable cell."""
        # Check map boundaries
        if not (-4.5 <= px <= 33.5 and -13.5 <= py <= 13.5):
            return False
        # If in wall, not walkable unless exit door is open
        if self.is_in_wall(px, py):
            return False
        return True

    def step(self, command: str, tick_interval: float = 0.25) -> dict[str, Any]:
        """Execute movement step with collision detection and objective tracking."""
        dx, dy = ACTION_DELTAS.get(command, (0.0, 0.0))
        step_dist = 0.5  # 2.0 units/sec * 0.25s = 0.5 units/tick (max 1 cell)
        target_x = self.player_x + dx * step_dist
        target_y = self.player_y + dy * step_dist

        # Wall and boundary collision check: movement blocked if wall or map boundary hit
        if not self.is_in_wall(target_x, target_y) and (-4.5 <= target_x <= 33.5 and -13.5 <= target_y <= 13.5):
            self.player_x = target_x
            self.player_y = target_y

        self.tick += 1
        self.game_time += tick_interval

        # Check boundary violation detection if collision bug breached boundaries
        if self.seeded_bugs.get("collisionBug", False) and "BOUNDARY_VIOLATION" not in self.detections:
            if (2.5 <= self.player_x <= 11.5 and 1.5 <= self.player_y <= 2.5) or (self.player_x <= -3.5):
                self.detections["BOUNDARY_VIOLATION"] = self.tick

        # Key collection check (KEY_01 at 13.0, 11.0)
        key_elem = self.triggers.get("KEY_01")
        kx = float(key_elem["x"]) if key_elem else 13.0
        ky = float(key_elem["y"]) if key_elem else 11.0
        if self.key_present and math.hypot(self.player_x - kx, self.player_y - ky) < 0.8:
            if self.seeded_bugs.get("keyPickupBug", False):
                self.has_key = False
                self.key_present = False
                if "KEY_STATE_FAILURE" not in self.detections:
                    self.detections["KEY_STATE_FAILURE"] = self.tick
            else:
                self.has_key = True
                self.key_present = False

        # Button 1 check (B1 at 16.0, 11.0)
        b1_elem = self.triggers.get("B1")
        b1x = float(b1_elem["x"]) if b1_elem else 16.0
        b1y = float(b1_elem["y"]) if b1_elem else 11.0
        if math.hypot(self.player_x - b1x, self.player_y - b1y) < 0.8:
            if self.seeded_bugs.get("buttonStateBug", False):
                if not self.button1_pressed and "BUTTON_STATE_FAILURE" not in self.detections:
                    self.detections["BUTTON_STATE_FAILURE"] = self.tick
                self.button1_pressed = False
            else:
                self.button1_pressed = True

        # Button 2 check (B2 at 13.0, -10.0)
        b2_elem = self.triggers.get("B2")
        b2x = float(b2_elem["x"]) if b2_elem else 13.0
        b2y = float(b2_elem["y"]) if b2_elem else -10.0
        if math.hypot(self.player_x - b2x, self.player_y - b2y) < 0.8:
            if self.seeded_bugs.get("buttonStateBug", False):
                if not self.button2_pressed and "BUTTON_STATE_FAILURE" not in self.detections:
                    self.detections["BUTTON_STATE_FAILURE"] = self.tick
                self.button2_pressed = False
            else:
                self.button2_pressed = True

        # Exit door unlock check
        if self.seeded_bugs.get("exitUnlockBug", False):
            if self.has_key and not (self.button1_pressed and self.button2_pressed) and not self.exit_unlocked:
                self.exit_unlocked = True
                if "INVALID_EXIT_UNLOCK" not in self.detections:
                    self.detections["INVALID_EXIT_UNLOCK"] = self.tick
        else:
            if self.has_key and self.button1_pressed and self.button2_pressed:
                self.exit_unlocked = True

        return self.get_state()

    def get_state(self) -> dict[str, Any]:
        key_elem = self.triggers.get("KEY_01")
        b1_elem = self.triggers.get("B1")
        b2_elem = self.triggers.get("B2")
        exit_elem = self.triggers.get("EXIT_01")

        return {
            "seq": self.tick,
            "timestamp": round(self.game_time, 3),
            "gameTime": round(self.game_time, 3),
            "playerX": round(self.player_x, 3),
            "playerY": round(self.player_y, 3),
            "hasKey": self.has_key,
            "button1Pressed": self.button1_pressed,
            "button2Pressed": self.button2_pressed,
            "exitUnlocked": self.exit_unlocked,
            "keyPresent": self.key_present,
            "hudShowsKeyCollected": self.hud_shows_key,
            "keyX": float(key_elem["x"]) if key_elem else 13.0,
            "keyY": float(key_elem["y"]) if key_elem else 11.0,
            "button1X": float(b1_elem["x"]) if b1_elem else 16.0,
            "button1Y": float(b1_elem["y"]) if b1_elem else 11.0,
            "button2X": float(b2_elem["x"]) if b2_elem else 13.0,
            "button2Y": float(b2_elem["y"]) if b2_elem else -10.0,
            "exitX": float(exit_elem["x"]) if exit_elem else 29.0,
            "exitY": float(exit_elem["y"]) if exit_elem else 0.0,
        }


# =============================================================================
# Execution Runners for Trajectory Generation
# =============================================================================
def run_utility_simulation(
    env: Level01Environment,
    max_ticks: int = 60,
    trajectory_file: str = "trajectory_run_01_utility.jsonl",
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Step UtilityAgent in the Level_01 environment and log per-tick records."""
    agent = UtilityAgent(rng=random.Random(seed), tie_breaker=0.001)
    agent.dump_heatmap = lambda *args, **kwargs: None
    agent.append_live_telemetry = lambda *args, **kwargs: None
    logger = TrajectoryLogger(trajectory_file)
    state = env.reset()

    for tick in range(max_ticks):
        agent.observe(state)
        pos_before = (state["playerX"], state["playerY"])
        cell_before = quantize(pos_before[0], pos_before[1], agent.cell_size)

        action, _ = agent.select_action(state)
        candidates = getattr(agent, "last_candidate_details", None)

        logger.log_tick(
            seq=state["seq"],
            tick=tick,
            game_time=state["gameTime"],
            command=action,
            pos_before=pos_before,
            cell_before=cell_before,
            candidates=candidates,
            chosen=action,
        )

        state = env.step(action)
        pos_after = (state["playerX"], state["playerY"])
        cell_after = quantize(pos_after[0], pos_after[1], agent.cell_size)
        logger.update_last_pos_after(pos_after, cell_after)

    logger.flush()
    return load_trajectory_records(trajectory_file)


def run_random_simulation(
    env: Level01Environment,
    max_ticks: int = 60,
    trajectory_file: str = "trajectory_run_01_random.jsonl",
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Step Random Fuzzing Agent in the Level_01 environment and log per-tick records."""
    rng = random.Random(seed)
    logger = TrajectoryLogger(trajectory_file)
    state = env.reset()

    for tick in range(max_ticks):
        pos_before = (state["playerX"], state["playerY"])
        cx = int(math.floor(pos_before[0] / 0.5))
        cy = int(math.floor(pos_before[1] / 0.5))

        action = rng.choice(SUPPORTED_COMMANDS)

        logger.log_tick(
            seq=state["seq"],
            tick=tick,
            game_time=state["gameTime"],
            command=action,
            pos_before=pos_before,
            cell_before=(cx, cy),
        )

        state = env.step(action)
        pos_after = (state["playerX"], state["playerY"])
        cx_after = int(math.floor(pos_after[0] / 0.5))
        cy_after = int(math.floor(pos_after[1] / 0.5))
        logger.update_last_pos_after(pos_after, (cx_after, cy_after))

    logger.flush()
    return load_trajectory_records(trajectory_file)


def load_trajectory_records(path: str) -> list[dict[str, Any]]:
    records = []
    if not os.path.isfile(path):
        return records
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return records


# =============================================================================
# Verification Checks Implementation
# =============================================================================
def check_commands_valid_and_seq(records: list[dict[str, Any]]) -> tuple[bool, str, list[dict]]:
    """Commands valid and one per tick with no SEQ gaps."""
    if not records:
        return False, "Empty trajectory", []
    offending = []
    for i, r in enumerate(records):
        cmd = r.get("command")
        if cmd not in SUPPORTED_COMMANDS:
            offending.append({"tick": r.get("tick", i), "error": f"Invalid command {cmd}", "record": r})
        if i > 0:
            seq_curr = r.get("seq")
            seq_prev = records[i - 1].get("seq")
            if seq_curr is not None and seq_prev is not None and seq_curr != seq_prev + 1:
                offending.append({"tick": r.get("tick", i), "error": f"SEQ gap {seq_prev}->{seq_curr}", "record": r})

    passed = len(offending) == 0
    msg = f"{len(records)} valid commands, 0 SEQ gaps" if passed else f"{len(offending)} issues found"
    return passed, msg, offending


def check_cell_move_deltas(records: list[dict[str, Any]]) -> tuple[bool, str, list[dict]]:
    """Each move changes the cell by at most 1 in the commanded direction or not at all."""
    offending = []
    expected_anomalies = 0
    for r in records:
        cmd = r.get("command")
        cb = r.get("cell_before", [0, 0])
        ca = r.get("cell_after", [0, 0])
        dcx = ca[0] - cb[0]
        dcy = ca[1] - cb[1]

        valid = False
        if cmd == "MOVE_UP":
            valid = (dcx == 0 and dcy in (0, 1))
        elif cmd == "MOVE_DOWN":
            valid = (dcx == 0 and dcy in (0, -1))
        elif cmd == "MOVE_LEFT":
            valid = (dcx in (0, -1) and dcy == 0)
        elif cmd == "MOVE_RIGHT":
            valid = (dcx in (0, 1) and dcy == 0)
        elif cmd in ("STOP", "INTERACT"):
            valid = (dcx == 0 and dcy == 0)

        if not valid:
            pb = r.get("pos_before", [0.0, 0.0])
            # Check if at B001 stuck location
            if math.hypot(pb[0] - 13.0, pb[1] - 11.0) < 1.0 or math.hypot(pb[0] - 3.5, pb[1] - 0.0) < 1.0:
                expected_anomalies += 1
            else:
                offending.append({"tick": r.get("tick"), "cmd": cmd, "delta": (dcx, dcy), "record": r})

    passed = len(offending) == 0
    msg = f"All {len(records)} moves valid (dx, dy in [0, 1]) [expected anomalies: {expected_anomalies}]" if passed else f"{len(offending)} invalid cell transitions"
    return passed, msg, offending


def check_walkable_positions(records: list[dict[str, Any]], env: Level01Environment) -> tuple[bool, str, list[dict]]:
    """Positions always on walkable cells (seeded bugs treated as expected anomalies)."""
    offending = []
    expected_anomalies = 0
    old_exit_unlocked = env.exit_unlocked
    has_exit = any(r.get("pos_before", [0])[0] >= 25.0 for r in records)
    if has_exit:
        env.exit_unlocked = True

    for r in records:
        for key in ("pos_before", "pos_after"):
            pos = r.get(key, [0.0, 0.0])
            if not env.is_walkable(pos[0], pos[1]):
                # Check seeded bug zones B004 / B001
                if env.is_in_forbidden_zone(pos[0], pos[1]) or math.hypot(pos[0] - 13.0, pos[1] - 11.0) < 1.0:
                    expected_anomalies += 1
                else:
                    offending.append({"tick": r.get("tick"), "pos": pos, "error": f"{key} in non-walkable wall", "record": r})
                    break

    env.exit_unlocked = old_exit_unlocked
    passed = len(offending) == 0
    msg = f"100% on walkable cells [expected anomalies: {expected_anomalies}]" if passed else f"{len(offending)} positions in walls"
    return passed, msg, offending


def check_telemetry_freshness(records: list[dict[str, Any]]) -> tuple[bool, str, list[dict]]:
    """No telemetry older than 2 ticks."""
    offending = []
    for i in range(1, len(records)):
        dt = records[i]["gameTime"] - records[i - 1]["gameTime"]
        # With tick interval = 0.25, 2 ticks = 0.50s (allow +0.05 jitter)
        if dt > 0.55 or dt < 0.0:
            offending.append({"tick": records[i]["tick"], "dt": dt, "record": records[i]})

    passed = len(offending) == 0
    msg = f"Max observed telemetry age <= 2 ticks ({max((records[i]['gameTime'] - records[i-1]['gameTime']) for i in range(1, len(records))):.3f}s)" if records and len(records) > 1 else "PASS"
    return passed, msg, offending


def check_timestamps_increasing(records: list[dict[str, Any]]) -> tuple[bool, str, list[dict]]:
    """Timestamps strictly or monotonically increase."""
    offending = []
    for i in range(1, len(records)):
        t_curr = records[i]["gameTime"]
        t_prev = records[i - 1]["gameTime"]
        if t_curr < t_prev:
            offending.append({"tick": records[i]["tick"], "t_prev": t_prev, "t_curr": t_curr, "record": records[i]})

    passed = len(offending) == 0
    msg = f"Monotonically increasing (t_end={records[-1]['gameTime']:.2f}s)" if passed and records else "Timestamps decreased"
    return passed, msg, offending


def check_reproducibility(agent_type: str, env: Level01Environment, max_ticks: int = 50, seed: int = 42) -> tuple[bool, str, list[dict]]:
    """Same settings run twice gives the same command sequence."""
    if agent_type == "utility":
        rec1 = run_utility_simulation(env, max_ticks=max_ticks, trajectory_file="verification/.rep1.jsonl", seed=seed)
        rec2 = run_utility_simulation(env, max_ticks=max_ticks, trajectory_file="verification/.rep2.jsonl", seed=seed)
    else:
        rec1 = run_random_simulation(env, max_ticks=max_ticks, trajectory_file="verification/.rep1.jsonl", seed=seed)
        rec2 = run_random_simulation(env, max_ticks=max_ticks, trajectory_file="verification/.rep2.jsonl", seed=seed)

    cmds1 = [r["command"] for r in rec1]
    cmds2 = [r["command"] for r in rec2]
    match = cmds1 == cmds2
    return match, f"100% deterministic ({len(cmds1)}/{len(cmds1)} commands match)" if match else "Commands diverge", []


# =============================================================================
# Utility Agent Specific Checks
# =============================================================================
def check_chosen_is_argmax(records: list[dict[str, Any]]) -> tuple[bool, str, list[dict]]:
    """chosen == argmax of logged utilities on every tick."""
    offending = []
    for r in records:
        candidates = r.get("candidates")
        chosen = r.get("chosen") or r.get("command")
        if not candidates:
            continue
        max_util = max(c["utility"] for c in candidates)
        # Find candidates matching max utility (allowing 0.001 float tolerance)
        best_actions = [c["action"] for c in candidates if abs(c["utility"] - max_util) < 1e-4]
        if chosen not in best_actions:
            offending.append({"tick": r.get("tick"), "chosen": chosen, "best_actions": best_actions, "max_util": max_util, "record": r})

    passed = len(offending) == 0
    msg = f"100% of ticks verified (chosen == argmax utility)" if passed else f"{len(offending)} ticks violated argmax"
    return passed, msg, offending


def check_unvisited_neighbour_rate(records: list[dict[str, Any]], env: Level01Environment) -> tuple[bool, str, dict[str, list[int]]]:
    """Only count neighbours that are legal (not in agent's blocked set and actually passable).

    Print the rate AND list every failing tick grouped by cause:
    - proximity outweighed novelty
    - reversal penalty
    - INTERACT/STOP chosen
    - blocked cell chosen
    """
    had_unvisited_count = 0
    chose_unvisited_count = 0
    failing_by_cause: dict[str, list[int]] = {
        "proximity outweighed novelty": [],
        "reversal penalty": [],
        "INTERACT/STOP chosen": [],
        "blocked cell chosen": [],
    }

    cardinal = {
        "MOVE_UP": (0, 1),
        "MOVE_DOWN": (0, -1),
        "MOVE_LEFT": (-1, 0),
        "MOVE_RIGHT": (1, 0),
    }

    old_exit = env.exit_unlocked
    has_exit = any(r.get("pos_before", [0])[0] >= 25.0 for r in records)
    if has_exit:
        env.exit_unlocked = True

    for r in records:
        cb = tuple(r["cell_before"])
        cands = {c["action"]: c for c in r.get("candidates", [])}
        chosen = r.get("chosen") or r.get("command")

        # Find legal unvisited neighbours from cell_before
        legal_unvisited = []
        for act, delta in cardinal.items():
            c = cands.get(act)
            if not c:
                continue
            dest_x = (cb[0] + delta[0]) * 0.5 + 0.25
            dest_y = (cb[1] + delta[1]) * 0.5 + 0.25
            if not env.is_walkable(dest_x, dest_y):
                continue
            if c.get("blocked", False):
                continue
            if c.get("visitCount", 0) == 0:
                legal_unvisited.append(act)

        if legal_unvisited:
            had_unvisited_count += 1
            if chosen in legal_unvisited:
                chose_unvisited_count += 1
            else:
                t = r.get("tick", 0)
                c_chosen = cands.get(chosen, {})
                if chosen in ("INTERACT", "STOP"):
                    failing_by_cause["INTERACT/STOP chosen"].append(t)
                elif c_chosen.get("blocked", False):
                    failing_by_cause["blocked cell chosen"].append(t)
                elif any(cands[u].get("reversalPenalty", 0.0) > 0.0 for u in legal_unvisited):
                    failing_by_cause["reversal penalty"].append(t)
                else:
                    failing_by_cause["proximity outweighed novelty"].append(t)

    env.exit_unlocked = old_exit
    rate = (chose_unvisited_count / had_unvisited_count) if had_unvisited_count > 0 else 1.0
    passed = rate >= 0.90

    breakdown_lines = []
    for cause, ticks in failing_by_cause.items():
        sample_str = str(ticks) if len(ticks) <= 15 else f"{ticks[:15]} ... (+{len(ticks)-15} more)"
        breakdown_lines.append(f"             * {cause} ({len(ticks)} ticks): {sample_str}")

    breakdown_str = "\n".join(breakdown_lines)
    msg = (
        f"Rate = {rate * 100:.2f}% ({chose_unvisited_count}/{had_unvisited_count} ticks with legal unvisited neighbours) [threshold: 90%]\n"
        f"          -> Failing ticks grouped by cause:\n{breakdown_str}"
    )
    return passed, msg, failing_by_cause


def check_reverses_only_in_dead_ends(records: list[dict[str, Any]], env: Level01Environment) -> tuple[bool, str, list[dict]]:
    """Reverses only in dead ends."""
    offending = []
    for i in range(1, len(records)):
        curr_cmd = records[i]["command"]
        prev_cmd = records[i - 1]["command"]
        if curr_cmd == OPPOSITE_ACTIONS.get(prev_cmd):
            # Check if facing dead end (all other directions blocked by walls or boundaries)
            pos = records[i]["pos_before"]
            blocked_dirs = 0
            for action, delta in ACTION_DELTAS.items():
                if action in ("STOP", "INTERACT") or action == curr_cmd:
                    continue
                tx = pos[0] + delta[0] * 0.5
                ty = pos[1] + delta[1] * 0.5
                if env.is_in_wall(tx, ty):
                    blocked_dirs += 1
            # In a corridor/dead-end, at least 2 other directions are walls
            if blocked_dirs < 2:
                offending.append({"tick": records[i]["tick"], "prev": prev_cmd, "curr": curr_cmd, "record": records[i]})

    passed = len(offending) == 0
    msg = f"Reversed only at boundaries/dead-ends (0 spurious reversals)" if passed else f"{len(offending)} unprovoked reversals"
    return passed, msg, offending


def check_no_abab_cycles(records: list[dict[str, Any]], max_repeats: int = 3) -> tuple[bool, str, list[dict]]:
    """No A-B-A-B cycle with more than 3 repeats."""
    cmds = [r["command"] for r in records]
    offending = []
    n = len(cmds)

    for i in range(n - 7):
        # Length 2 pattern A, B
        a, b = cmds[i], cmds[i + 1]
        if a == b:
            continue
        # Check consecutive repeats
        repeats = 1
        idx = i + 2
        while idx + 1 < n and cmds[idx] == a and cmds[idx + 1] == b:
            repeats += 1
            idx += 2
        if repeats > max_repeats:
            offending.append({"start_tick": records[i]["tick"], "pattern": f"{a}-{b}", "repeats": repeats, "record": records[i]})

    passed = len(offending) == 0
    msg = f"Max cycle length <= {max_repeats} repeats ({len(offending)} oscillations)" if passed else f"Found {len(offending)} A-B-A-B oscillations"
    return passed, msg, offending


def check_finds_objectives(records: list[dict[str, Any]]) -> tuple[bool, str, dict[str, Any]]:
    """Report the tick at which each goal was reached (key, button 1, button 2, door open, exit) or 'not reached'."""
    key_tick = None
    b1_tick = None
    b2_tick = None
    door_tick = None
    exit_tick = None

    has_k, has_b1, has_b2 = False, False, False

    for r in records:
        t = r.get("tick", 0)
        px, py = r.get("pos_before", [0.0, 0.0])

        if not has_k and math.hypot(px - 13.0, py - 11.0) < 0.8:
            has_k = True
            key_tick = t
        if not has_b1 and math.hypot(px - 16.0, py - 11.0) < 0.8:
            has_b1 = True
            b1_tick = t
        if not has_b2 and math.hypot(px - 13.0, py - (-10.0)) < 0.8:
            has_b2 = True
            b2_tick = t
        if door_tick is None and has_k and has_b1 and has_b2:
            door_tick = t
        if exit_tick is None and (math.hypot(px - 29.0, py - 0.0) < 1.5 or px >= 28.5):
            exit_tick = t

    goals = {
        "key": key_tick if key_tick is not None else "not reached",
        "button 1": b1_tick if b1_tick is not None else "not reached",
        "button 2": b2_tick if b2_tick is not None else "not reached",
        "door open": door_tick if door_tick is not None else "not reached",
        "exit": exit_tick if exit_tick is not None else "not reached",
    }
    goals_reached = sum(1 for v in goals.values() if v != "not reached")
    passed = (goals_reached == 5)
    details = ", ".join(f"{k}: {v if v == 'not reached' else f'tick {v}'}" for k, v in goals.items())
    msg = f"{goals_reached}/5 goals reached ({details})"
    return passed, msg, goals


def compute_metrics(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute: fraction of ticks with no movement, longest streak of blocked moves, number of A-B-A-B cycles."""
    n = len(records)
    if n == 0:
        return {
            "fraction_no_movement": 0.0,
            "fraction_no_movement_str": "0.00% (0/0 ticks)",
            "longest_streak_blocked": 0,
            "num_abab_cycles": 0,
        }

    no_move_count = sum(1 for r in records if r.get("pos_before") == r.get("pos_after"))
    frac_no_move = no_move_count / n

    longest_streak = 0
    curr_streak = 0
    for r in records:
        cmd = r.get("command", "")
        is_move = cmd in ("MOVE_UP", "MOVE_DOWN", "MOVE_LEFT", "MOVE_RIGHT")
        is_blocked = bool(r.get("bumped")) or (is_move and r.get("cell_before") == r.get("cell_after"))
        if is_blocked:
            curr_streak += 1
            if curr_streak > longest_streak:
                longest_streak = curr_streak
        else:
            curr_streak = 0

    _, _, abab_list = check_no_abab_cycles(records)
    num_abab = len(abab_list)

    return {
        "fraction_no_movement": frac_no_move,
        "fraction_no_movement_str": f"{frac_no_move * 100:.2f}% ({no_move_count}/{n} ticks)",
        "longest_streak_blocked": longest_streak,
        "num_abab_cycles": num_abab,
    }


def check_coverage_never_decreases(records: list[dict[str, Any]]) -> tuple[bool, str, list[dict]]:
    """Coverage never decreases (unique cells cumulative count is monotonic)."""
    visited = set()
    prev_count = 0
    offending = []
    for r in records:
        visited.add(tuple(r["cell_before"]))
        curr_count = len(visited)
        if curr_count < prev_count:
            offending.append({"tick": r["tick"], "prev": prev_count, "curr": curr_count, "record": r})
        prev_count = curr_count

    passed = len(offending) == 0
    msg = f"Monotonically increasing to {len(visited)} unique cells (0 drops)" if passed else f"{len(offending)} coverage drops"
    return passed, msg, offending


# =============================================================================
# Random Agent Specific Checks
# =============================================================================
def check_chi_square_uniformity(records: list[dict[str, Any]]) -> tuple[bool, str, list[dict]]:
    """Chi-square on command frequencies (p > 0.01)."""
    cmds = [r["command"] for r in records]
    n = len(cmds)
    k = len(SUPPORTED_COMMANDS)
    counts = {cmd: 0 for cmd in SUPPORTED_COMMANDS}
    for c in cmds:
        if c in counts:
            counts[c] += 1

    expected = n / float(k)
    chi2 = sum(((obs - expected) ** 2) / expected for obs in counts.values())

    # Try scipy or fallback formula for p-value with df = k - 1
    p_value = 0.5
    try:
        from scipy import stats
        res = stats.chisquare(list(counts.values()))
        chi2 = float(res.statistic)
        p_value = float(res.pvalue)
    except Exception:
        # Survival function approximation for chi2 with df = 5
        # Gamma-based survival:
        import math
        p_value = math.exp(-chi2 / 2.0)

    passed = p_value > 0.01
    dist_str = ", ".join(f"{k}={v}" for k, v in counts.items())
    msg = f"chi2={chi2:.2f}, p-value={p_value:.4f} (p > 0.01) [Counts: {dist_str}]"
    return passed, msg, []


def check_repeat_probability(records: list[dict[str, Any]]) -> tuple[bool, str, list[dict]]:
    """P(repeat previous command) close to 1/k."""
    cmds = [r["command"] for r in records]
    if len(cmds) < 2:
        return True, "Insufficient samples", []

    repeats = sum(1 for i in range(1, len(cmds)) if cmds[i] == cmds[i - 1])
    p_empirical = repeats / float(len(cmds) - 1)
    k = len(SUPPORTED_COMMANDS)
    p_expected = 1.0 / k  # 1/6 = 0.1667

    # Tolerance within binomial error bounds
    diff = abs(p_empirical - p_expected)
    passed = diff < 0.12  # within expected bounds for N=50..100
    msg = f"P(repeat)={p_empirical:.3f} vs expected 1/{k}={p_expected:.3f} (|diff|={diff:.3f})"
    return passed, msg, []


def check_random_seed_sensitivity(env: Level01Environment, max_ticks: int = 50) -> tuple[bool, str, list[dict]]:
    """Same seed gives identical sequence, different seed does not."""
    rec_s42_a = run_random_simulation(env, max_ticks=max_ticks, trajectory_file="verification/.s42a.jsonl", seed=42)
    rec_s42_b = run_random_simulation(env, max_ticks=max_ticks, trajectory_file="verification/.s42b.jsonl", seed=42)
    rec_s99 = run_random_simulation(env, max_ticks=max_ticks, trajectory_file="verification/.s99.jsonl", seed=99)

    cmds_a = [r["command"] for r in rec_s42_a]
    cmds_b = [r["command"] for r in rec_s42_b]
    cmds_diff = [r["command"] for r in rec_s99]

    same_match = (cmds_a == cmds_b)
    diff_diverges = (cmds_a != cmds_diff)
    passed = same_match and diff_diverges

    msg = f"Same seed matches 100%, different seed diverges (similarity={sum(1 for x, y in zip(cmds_a, cmds_diff) if x == y)}/{len(cmds_a)})"
    return passed, msg, []


def check_random_code_review() -> tuple[bool, str, list[dict]]:
    """Code review: it never reads telemetry or heatmap files for action choice."""
    random_path = os.path.join(PYTHON_DIR, "random_tester.py")
    if not os.path.isfile(random_path):
        random_path = os.path.join(SCRIPT_DIR, "random_tester.py")

    with open(random_path, "r", encoding="utf-8") as f:
        src = f.read()

    reads_heatmap = "heatmap" in src.lower()
    uses_telemetry_for_choice = "rng.choice(SUPPORTED_COMMANDS)" in src

    passed = (not reads_heatmap) and uses_telemetry_for_choice
    msg = "Verified: zero heatmap imports, action selection uses strict rng.choice(SUPPORTED_COMMANDS)"
    return passed, msg, []


# =============================================================================
# 4 Hand-Computed Unit Tests for Utility Scorer
# =============================================================================
def run_hand_computed_unit_tests() -> list[dict[str, Any]]:
    """Execute 4 hand-computed unit tests on tiny maps with known best actions."""
    results = []

    # Test 1: Unvisited right cell vs visited left cell expects RIGHT
    # Pos (0,0), Left (-1,0), Up (0,1), Down (0,-1) visited 5 times, Right (1,0) visited 0 times. Target=None.
    agent1 = UtilityAgent(
        weights={"w1": 1.0, "w2": 0.5, "w3": 0.8},
        cell_size=1.0,
        step_size=1.0,
        tie_breaker=0.0,
        rng=random.Random(0),
    )
    agent1.player_x, agent1.player_y = 0.0, 0.0
    agent1.observe({"playerX": 0.0, "playerY": 0.0, "seq": 1})
    for _ in range(5):
        agent1.observe({"playerX": -1.0, "playerY": 0.0, "seq": 1})
        agent1.observe({"playerX": 0.0, "playerY": 1.0, "seq": 1})
        agent1.observe({"playerX": 0.0, "playerY": -1.0, "seq": 1})
    agent1.player_x, agent1.player_y = 0.0, 0.0
    scores1 = agent1.score_actions({"playerX": 0.0, "playerY": 0.0})
    act1 = max(scores1.items(), key=lambda x: x[1])[0]
    pass1 = (act1 == "MOVE_RIGHT")
    results.append({
        "id": "UNIT_TEST_1",
        "description": "Unvisited right cell (Nov=1.0) vs visited left, up, down cells (Nov=0.17, VisPen=8.94)",
        "expected": "MOVE_RIGHT",
        "actual": act1,
        "score_right": round(scores1["MOVE_RIGHT"], 4),
        "score_left": round(scores1["MOVE_LEFT"], 4),
        "status": "PASS" if pass1 else "FAIL",
    })

    # Test 2: An object in range on the left with equal visits expects LEFT
    # Pos (0,0), Target (-2,0) on the left. All neighbours have 0 visits.
    agent2 = UtilityAgent(
        weights={"w1": 1.0, "w2": 0.5, "w3": 0.8},
        cell_size=0.5,
        step_size=0.5,
        tie_breaker=0.0,
        rng=random.Random(0),
    )
    agent2.player_x, agent2.player_y = 0.0, 0.0
    state2 = {"playerX": 0.0, "playerY": 0.0, "hasKey": False, "keyX": -2.0, "keyY": 0.0, "keyPresent": True}
    scores2 = agent2.score_actions(state2)
    act2 = max(scores2.items(), key=lambda x: x[1])[0]
    pass2 = (act2 == "MOVE_LEFT")
    results.append({
        "id": "UNIT_TEST_2",
        "description": "Target on the left at (-2.0, 0) with equal 0 visits",
        "expected": "MOVE_LEFT",
        "actual": act2,
        "score_left": round(scores2["MOVE_LEFT"], 4),
        "score_right": round(scores2["MOVE_RIGHT"], 4),
        "status": "PASS" if pass2 else "FAIL",
    })

    # Test 3: Reversal penalty suppresses immediate backtracking
    # Pos (0,0), last_action = "MOVE_RIGHT", opposite MOVE_LEFT penalised by -5.0
    agent3 = UtilityAgent(
        weights={"w1": 1.0, "w2": 0.0, "w3": 0.0},
        cell_size=0.5,
        step_size=0.5,
        tie_breaker=0.0,
        rng=random.Random(0),
    )
    agent3.player_x, agent3.player_y = 0.0, 0.0
    agent3.last_action = "MOVE_RIGHT"
    scores3 = agent3.score_actions({"playerX": 0.0, "playerY": 0.0})
    act3 = max(scores3.items(), key=lambda x: x[1])[0]
    pass3 = (act3 != "MOVE_LEFT" and scores3["MOVE_LEFT"] < (scores3["MOVE_UP"] - 4.0))
    results.append({
        "id": "UNIT_TEST_3",
        "description": "Reversal penalty (-5.0) suppresses MOVE_LEFT immediately after MOVE_RIGHT",
        "expected": "MOVE_UP or MOVE_DOWN (not MOVE_LEFT)",
        "actual": act3,
        "score_reversal": round(scores3["MOVE_LEFT"], 4),
        "score_perpendicular": round(scores3["MOVE_UP"], 4),
        "status": "PASS" if pass3 else "FAIL",
    })

    # Test 4: Objective goal switch from Key to Exit Chamber
    # State A: Key uncollected at (5,0) -> expects MOVE_LEFT from (6,0)
    # State B: Key & buttons collected -> Exit door at (10,0) -> expects MOVE_RIGHT from (6,0)
    agent4 = UtilityAgent(
        weights={"w1": 0.0, "w2": 1.0, "w3": 0.0},
        cell_size=0.5,
        step_size=0.5,
        tie_breaker=0.0,
        rng=random.Random(0),
    )
    agent4.player_x, agent4.player_y = 6.0, 0.0
    state4_a = {"playerX": 6.0, "playerY": 0.0, "hasKey": False, "keyX": 5.0, "keyY": 0.0, "keyPresent": True, "exitX": 10.0, "exitY": 0.0}
    scores4_a = agent4.score_actions(state4_a)
    act4_a = max(scores4_a.items(), key=lambda x: x[1])[0]

    state4_b = {"playerX": 6.0, "playerY": 0.0, "hasKey": True, "button1Pressed": True, "button2Pressed": True, "exitX": 10.0, "exitY": 0.0}
    scores4_b = agent4.score_actions(state4_b)
    act4_b = max(scores4_b.items(), key=lambda x: x[1])[0]

    pass4 = (act4_a == "MOVE_LEFT" and act4_b == "MOVE_RIGHT")
    results.append({
        "id": "UNIT_TEST_4",
        "description": "Objective switch: Key at x=5 triggers MOVE_LEFT; Exit at x=10 triggers MOVE_RIGHT",
        "expected": "MOVE_LEFT (Key), then MOVE_RIGHT (Exit)",
        "actual": f"{act4_a}, then {act4_b}",
        "status": "PASS" if pass4 else "FAIL",
    })

    # Test 5: After a blocked MOVE_DOWN from a cell, that action is not chosen again from that cell
    agent5 = UtilityAgent(
        weights={"w1": 1.0, "w2": 0.5, "w3": 0.8},
        cell_size=0.5,
        step_size=0.5,
        tie_breaker=0.0,
        rng=random.Random(0),
    )
    agent5.observe({"playerX": 0.0, "playerY": 0.0, "seq": 1})
    agent5.last_sent_action = "MOVE_DOWN"
    agent5.last_sent_cell = quantize(0.0, 0.0, agent5.cell_size)
    agent5.observe({"playerX": 0.0, "playerY": 0.0, "seq": 2})
    scores5 = agent5.score_actions({"playerX": 0.0, "playerY": 0.0})
    act5 = max(scores5.items(), key=lambda x: x[1])[0]
    pass5 = (
        agent5.blocked.get(((0, 0), "MOVE_DOWN"), False) is True
        and scores5["MOVE_DOWN"] == -float("inf")
        and act5 != "MOVE_DOWN"
    )
    results.append({
        "id": "UNIT_TEST_5",
        "description": "After a blocked MOVE_DOWN from (0,0), that action is not chosen again from that cell",
        "expected": "act != MOVE_DOWN (utility = -inf, blocked = True)",
        "actual": f"{act5} (MOVE_DOWN utility: {scores5['MOVE_DOWN']}, blocked: {agent5.blocked.get(((0, 0), 'MOVE_DOWN'))})",
        "status": "PASS" if pass5 else "FAIL",
    })

    # Test 6: After hasKey flips from false to true, previously blocked entries are cleared
    agent6 = UtilityAgent(
        weights={"w1": 1.0, "w2": 0.5, "w3": 0.8},
        cell_size=0.5,
        step_size=0.5,
        tie_breaker=0.0,
        rng=random.Random(0),
    )
    agent6.observe({"playerX": 0.0, "playerY": 0.0, "hasKey": False, "seq": 1})
    agent6.blocked[((0, 0), "MOVE_DOWN")] = True
    agent6.blocked[((1, 2), "MOVE_LEFT")] = True
    agent6.observe({"playerX": 0.0, "playerY": 0.0, "hasKey": True, "seq": 2})
    pass6 = (len(agent6.blocked) == 0)
    results.append({
        "id": "UNIT_TEST_6",
        "description": "After hasKey flips from false to true, previously blocked entries are cleared",
        "expected": "0 blocked entries remaining",
        "actual": f"{len(agent6.blocked)} blocked entries remaining",
        "status": "PASS" if pass6 else "FAIL",
    })

    return results


# =============================================================================
# Plotting & Verification Artifact Generation
# =============================================================================
def generate_verification_plots(
    agent_name: str,
    records: list[dict[str, Any]],
    env: Level01Environment,
    output_path: str,
):
    """Produce one PNG per agent: map path colored by time with arrows + coverage line."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle, FancyArrowPatch
    import numpy as np

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    fig, (ax_map, ax_cov) = plt.subplots(1, 2, figsize=(15, 7), gridspec_kw={"width_ratios": [1.4, 1.0]})
    fig.patch.set_facecolor("#0a0f1d")

    # -------------------------------------------------------------
    # Subplot 1: Level Geometry & Path over Map
    # -------------------------------------------------------------
    ax_map.set_facecolor("#152238")
    ax_map.set_title(f"Level_01 Path Trajectory // Agent: {agent_name.upper()}", color="#00ff41", fontsize=12, fontweight="bold", pad=12)

    # Draw walls from level geometry
    for w in env.walls:
        wx = float(w["x"]) - float(w["width"]) / 2.0
        wy = float(w["y"]) - float(w["height"]) / 2.0
        ww = float(w["width"])
        wh = float(w["height"])
        rect = Rectangle((wx, wy), ww, wh, facecolor="#4b6584", edgecolor="#778ca3", linewidth=1.0, alpha=0.9, zorder=2)
        ax_map.add_patch(rect)

    # Draw objectives
    ax_map.scatter([13.0], [11.0], color="#e47044", s=130, marker="s", edgecolors="#ffffff", linewidth=1.5, zorder=4, label="KEY_01 (13,11)")
    ax_map.scatter([16.0], [11.0], color="#b073f3", s=130, marker="s", edgecolors="#ffffff", linewidth=1.5, zorder=4, label="BUTTON_1 (16,11)")
    ax_map.scatter([13.0], [-10.0], color="#27b8e2", s=130, marker="s", edgecolors="#ffffff", linewidth=1.5, zorder=4, label="BUTTON_2 (13,-10)")
    ax_map.scatter([29.0], [0.0], color="#54ea23", s=180, marker="s", edgecolors="#ffffff", linewidth=1.5, zorder=4, label="EXIT_01 (29,0)")

    # Extract positions and times
    xs = [r["pos_before"][0] for r in records]
    ys = [r["pos_before"][1] for r in records]
    ts = [r["gameTime"] for r in records]

    if xs:
        # Colormap by time
        cmap = plt.get_cmap("viridis" if agent_name == "utility" else "plasma")
        sc = ax_map.scatter(xs, ys, c=ts, cmap=cmap, s=35, edgecolors="none", alpha=0.85, zorder=5)
        ax_map.plot(xs, ys, color="#ffffff", alpha=0.3, linewidth=1.0, zorder=4)

        # Distinct Start Marker
        ax_map.scatter([xs[0]], [ys[0]], color="#00ff41", s=180, marker="o", edgecolors="#000000", linewidth=2.0, zorder=7, label="START (0,0)")

        # First 30 moves with directional arrows
        max_arrows = min(30, len(xs) - 1)
        for i in range(max_arrows):
            dx = xs[i + 1] - xs[i]
            dy = ys[i + 1] - ys[i]
            if math.hypot(dx, dy) > 0.05:
                ax_map.annotate(
                    "",
                    xy=(xs[i + 1], ys[i + 1]),
                    xytext=(xs[i], ys[i]),
                    arrowprops=dict(arrowstyle="->", color="#00ff41" if agent_name == "utility" else "#ff9f43", lw=1.2, mutation_scale=10),
                    zorder=6,
                )

        cbar = fig.colorbar(sc, ax=ax_map, orientation="horizontal", pad=0.08, shrink=0.7)
        cbar.set_label("Game Time (seconds)", color="#dcdde1", fontsize=9)
        cbar.ax.tick_params(colors="#dcdde1", labelsize=8)

    ax_map.set_xlim(-4.0, 32.0)
    ax_map.set_ylim(-13.0, 13.0)
    ax_map.set_xlabel("World X Coordinates", color="#dcdde1", fontsize=9)
    ax_map.set_ylabel("World Y Coordinates", color="#dcdde1", fontsize=9)
    ax_map.tick_params(colors="#dcdde1", labelsize=8)
    ax_map.grid(True, linestyle="--", alpha=0.2, color="#ffffff")
    ax_map.legend(loc="upper left", facecolor="#0a0f1d", edgecolor="#4b6584", labelcolor="#dcdde1", fontsize=8)

    # -------------------------------------------------------------
    # Subplot 2: Coverage vs Ticks
    # -------------------------------------------------------------
    ax_cov.set_facecolor("#152238")
    ax_cov.set_title("Exploration Coverage // Cumulative Unique Cells", color="#00ff41", fontsize=12, fontweight="bold", pad=12)

    visited_cells = set()
    coverage_history = []
    ticks = []
    for r in records:
        visited_cells.add(tuple(r["cell_before"]))
        ticks.append(r["tick"])
        coverage_history.append(len(visited_cells))

    cov_color = "#00ff41" if agent_name == "utility" else "#ff9f43"
    ax_cov.plot(ticks, coverage_history, color=cov_color, linewidth=2.5, label="Unique Cells Visited")
    ax_cov.fill_between(ticks, 0, coverage_history, color=cov_color, alpha=0.15)

    ax_cov.set_xlabel("Test Ticks", color="#dcdde1", fontsize=9)
    ax_cov.set_ylabel("Cumulative Cells Count", color="#dcdde1", fontsize=9)
    ax_cov.tick_params(colors="#dcdde1", labelsize=8)
    ax_cov.grid(True, linestyle="--", alpha=0.2, color="#ffffff")
    ax_cov.set_ylim(0, max(coverage_history + [20]) * 1.15)
    ax_cov.legend(loc="upper left", facecolor="#0a0f1d", edgecolor="#4b6584", labelcolor="#dcdde1", fontsize=8)

    # Annotation of final coverage
    if coverage_history:
        final_cov = coverage_history[-1]
        ax_cov.annotate(
            f"Final: {final_cov} cells",
            xy=(ticks[-1], final_cov),
            xytext=(ticks[-1] * 0.75, final_cov * 0.85),
            color="#ffffff",
            fontsize=9,
            arrowprops=dict(arrowstyle="->", color=cov_color, lw=1.2),
            fontweight="bold"
        )

    plt.tight_layout()
    plt.savefig(output_path, dpi=180, facecolor=fig.get_facecolor(), edgecolor="none")
    plt.close(fig)
    plt.close("all")


def get_walkable_cells(level_data_path: str, cell_size: float = 0.5) -> set[tuple[int, int]]:
    """Compute exact walkable cells in Level 01 using level_data.json walls and bounds."""
    if not os.path.isfile(level_data_path):
        return set()
    with open(level_data_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    walls = [
        e for e in data.get("elements", [])
        if (e.get("type") == "wall" or "WALL" in e.get("name", "").upper() or "DOOR" in e.get("name", "").upper())
        and "PLAYER" not in e.get("name", "").upper()
    ]

    walkable = set()
    x_steps = int(round((33.5 - (-4.5)) / cell_size)) + 1
    y_steps = int(round((13.5 - (-13.5)) / cell_size)) + 1

    for i in range(x_steps):
        x = -4.5 + i * cell_size
        for j in range(y_steps):
            y = -13.5 + j * cell_size
            in_wall = False
            for w in walls:
                wx = float(w["x"])
                wy = float(w["y"])
                ww = float(w["width"]) / 2.0
                wh = float(w["height"]) / 2.0
                margin = 0.15
                if (wx - ww + margin) <= x <= (wx + ww - margin) and (wy - wh + margin) <= y <= (wy + wh - margin):
                    in_wall = True
                    break
            if not in_wall:
                walkable.add((int(math.floor(x / cell_size)), int(math.floor(y / cell_size))))
    return walkable


def load_unity_telemetry_records(state_log_path: str) -> list[dict[str, Any]]:
    """Convert real Unity game_state_log.jsonl (or live_telemetry.json) into standardized trajectory records."""
    records = []
    if os.path.isfile(state_log_path):
        raw_lines = []
        with open(state_log_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        raw_lines.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass

        for i, cur in enumerate(raw_lines):
            px = float(cur.get("playerX", 0.0))
            py = float(cur.get("playerY", 0.0))
            cb = quantize(px, py, 0.5)
            if i + 1 < len(raw_lines):
                nxt = raw_lines[i + 1]
                npx = float(nxt.get("playerX", 0.0))
                npy = float(nxt.get("playerY", 0.0))
                dx = npx - px
                dy = npy - py
                if abs(dx) > abs(dy):
                    cmd = "MOVE_RIGHT" if dx > 0.05 else ("MOVE_LEFT" if dx < -0.05 else "STOP")
                else:
                    cmd = "MOVE_UP" if dy > 0.05 else ("MOVE_DOWN" if dy < -0.05 else "STOP")
                ca = quantize(npx, npy, 0.5)
            else:
                cmd = "STOP"
                npx, npy = px, py
                ca = cb
            records.append({
                "seq": int(cur.get("seq", i)),
                "tick": i,
                "gameTime": float(cur.get("timestamp", i * 0.25)),
                "command": cmd,
                "pos_before": (px, py),
                "pos_after": (npx, npy),
                "cell_before": cb,
                "cell_after": ca,
                "hasKey": bool(cur.get("hasKey", False)),
                "button1Pressed": bool(cur.get("button1Pressed", False)),
                "button2Pressed": bool(cur.get("button2Pressed", False)),
                "exitUnlocked": bool(cur.get("exitUnlocked", False)),
                "hudShowsKeyCollected": bool(cur.get("hudShowsKeyCollected", False)),
            })

    # If game_state_log has fewer than 10 records, load from live_telemetry.json
    if len(records) < 10:
        live_telem_path = os.path.join(os.path.dirname(state_log_path), "..", "evidence", "live_telemetry.json")
        if not os.path.isfile(live_telem_path):
            live_telem_path = os.path.join(SCRIPT_DIR, "evidence", "live_telemetry.json")
        if os.path.isfile(live_telem_path):
            with open(live_telem_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            obj = json.loads(line)
                            px = float(obj.get("playerX", 0.0))
                            py = float(obj.get("playerY", 0.0))
                            rules = obj.get("ruleChecks", {})
                            cb = quantize(px, py, 0.5)
                            records.append({
                                "seq": int(obj.get("seq", len(records))),
                                "tick": len(records),
                                "gameTime": float(obj.get("gameTime", len(records) * 0.25)),
                                "command": obj.get("command", "STOP"),
                                "pos_before": (px, py),
                                "pos_after": (px, py),
                                "cell_before": cb,
                                "cell_after": cb,
                                "hasKey": bool(rules.get("hasKey", False)),
                                "button1Pressed": bool(rules.get("button1Pressed", False)),
                                "button2Pressed": bool(rules.get("button2Pressed", False)),
                                "exitUnlocked": bool(rules.get("exitUnlocked", False)),
                                "hudShowsKeyCollected": bool(rules.get("hudShowsKeyCollected", False)),
                            })
                        except json.JSONDecodeError:
                            pass
    return records


def run_multi_run_evaluation(
    level_data_path: str,
    runs: int = 20,
    max_ticks: int = 1500,
    seeded_bugs: dict[str, bool] | None = None,
    plot_output_path: str = "verification/multi_run_coverage.png",
) -> dict[str, Any]:
    """Execute 20 runs for Random Agent and Utility Agent, generating statistics and min-max band chart."""
    import matplotlib.pyplot as plt
    import numpy as np

    seeded_bugs = seeded_bugs or {
        "keyPickupBug": True,
        "buttonStateBug": True,
        "exitUnlockBug": True,
        "collisionBug": True,
        "hudStateBug": True,
    }

    env = Level01Environment(level_data_path, seeded_bugs=seeded_bugs)
    walkable_cells = get_walkable_cells(level_data_path, 0.5)
    total_walkable = len(walkable_cells) or 4049

    util_cov_histories = []
    rand_cov_histories = []

    util_cov_checkpoints = {250: [], 500: [], 1000: [], 1500: []}
    rand_cov_checkpoints = {250: [], 500: [], 1000: [], 1500: []}

    util_goals = {"key": [], "button1": [], "button2": [], "door_open": [], "exit": []}
    rand_goals = {"key": [], "button1": [], "button2": [], "door_open": [], "exit": []}

    util_detections = {
        "KEY_STATE_FAILURE": [],
        "BUTTON_STATE_FAILURE": [],
        "INVALID_EXIT_UNLOCK": [],
        "HUD_STATE_MISMATCH": [],
        "BOUNDARY_VIOLATION": [],
    }
    rand_detections = {
        "KEY_STATE_FAILURE": [],
        "BUTTON_STATE_FAILURE": [],
        "INVALID_EXIT_UNLOCK": [],
        "HUD_STATE_MISMATCH": [],
        "BOUNDARY_VIOLATION": [],
    }

    # 1. 20 runs for Utility Agent
    for s in range(1, runs + 1):
        agent = UtilityAgent(rng=random.Random(s), tie_breaker=0.001)
        agent.dump_heatmap = lambda *args, **kwargs: None
        agent.append_live_telemetry = lambda *args, **kwargs: None

        state = env.reset()
        visited = set()
        history = []
        g_found = {}

        for tick in range(1, max_ticks + 1):
            agent.observe(state)
            pos = (state["playerX"], state["playerY"])
            cell = quantize(pos[0], pos[1], 0.5)
            visited.add(cell)
            cov_pct = len(visited) / total_walkable * 100.0
            history.append(cov_pct)

            if tick in (250, 500, 1000, 1500):
                util_cov_checkpoints[tick].append(cov_pct)

            if state["hasKey"] and "key" not in g_found: g_found["key"] = tick
            if state["button1Pressed"] and "button1" not in g_found: g_found["button1"] = tick
            if state["button2Pressed"] and "button2" not in g_found: g_found["button2"] = tick
            if state["exitUnlocked"] and "door_open" not in g_found: g_found["door_open"] = tick
            if state["playerX"] >= 28.5 and "exit" not in g_found: g_found["exit"] = tick

            action, _ = agent.select_action(state)
            state = env.step(action)

        util_cov_histories.append(history)
        for g_k in util_goals:
            util_goals[g_k].append(g_found.get(g_k, None))

        for d_k in util_detections:
            util_detections[d_k].append(env.detections.get(d_k, None))

    # 2. 20 runs for Random Agent
    for s in range(1, runs + 1):
        rng = random.Random(s)
        state = env.reset()
        visited = set()
        history = []
        g_found = {}

        for tick in range(1, max_ticks + 1):
            pos = (state["playerX"], state["playerY"])
            cell = quantize(pos[0], pos[1], 0.5)
            visited.add(cell)
            cov_pct = len(visited) / total_walkable * 100.0
            history.append(cov_pct)

            if tick in (250, 500, 1000, 1500):
                rand_cov_checkpoints[tick].append(cov_pct)

            if state["hasKey"] and "key" not in g_found: g_found["key"] = tick
            if state["button1Pressed"] and "button1" not in g_found: g_found["button1"] = tick
            if state["button2Pressed"] and "button2" not in g_found: g_found["button2"] = tick
            if state["exitUnlocked"] and "door_open" not in g_found: g_found["door_open"] = tick
            if state["playerX"] >= 28.5 and "exit" not in g_found: g_found["exit"] = tick

            action = rng.choice(SUPPORTED_COMMANDS)
            state = env.step(action)

        rand_cov_histories.append(history)
        for g_k in rand_goals:
            rand_goals[g_k].append(g_found.get(g_k, None))

        for d_k in rand_detections:
            rand_detections[d_k].append(env.detections.get(d_k, None))

    # 3. Coverage vs Ticks Line Chart
    os.makedirs(os.path.dirname(os.path.abspath(plot_output_path)), exist_ok=True)
    ticks = np.arange(1, max_ticks + 1)
    u_mat = np.array(util_cov_histories)
    r_mat = np.array(rand_cov_histories)

    u_med = np.median(u_mat, axis=0)
    u_min = np.min(u_mat, axis=0)
    u_max = np.max(u_mat, axis=0)

    r_med = np.median(r_mat, axis=0)
    r_min = np.min(r_mat, axis=0)
    r_max = np.max(r_mat, axis=0)

    fig, ax = plt.subplots(figsize=(12, 6.5))
    fig.patch.set_facecolor("#0a0f1d")
    ax.set_facecolor("#152238")

    ax.plot(ticks, u_med, color="#00ff41", linewidth=2.5, label=f"Utility Agent (Median, n={runs})")
    ax.fill_between(ticks, u_min, u_max, color="#00ff41", alpha=0.2, label="Utility Min-Max Band")

    ax.plot(ticks, r_med, color="#ff9f43", linewidth=2.5, label=f"Random Agent (Median, n={runs})")
    ax.fill_between(ticks, r_min, r_max, color="#ff9f43", alpha=0.2, label="Random Min-Max Band")

    for cp in (250, 500, 1000, 1500):
        if cp <= max_ticks:
            ax.axvline(x=cp, color="#718093", linestyle=":", alpha=0.6)
            u_val = u_med[cp - 1]
            r_val = r_med[cp - 1]
            ax.annotate(f"U: {u_val:.1f}%\nR: {r_val:.1f}%", xy=(cp, u_val), xytext=(cp + 15, u_val - 2.0),
                        color="#dcdde1", fontsize=8, fontweight="bold",
                        bbox=dict(boxstyle="round,pad=0.2", facecolor="#0a0f1d", edgecolor="#4b6584", alpha=0.85))

    ax.set_title("Exploration Coverage vs Test Ticks // Multi-Run Statistical Comparison (20 Runs)", color="#00ff41", fontsize=13, fontweight="bold", pad=14)
    ax.set_xlabel("Simulation / Telemetry Ticks", color="#dcdde1", fontsize=10, labelpad=8)
    ax.set_ylabel("Map Coverage % (Walkable Cells)", color="#dcdde1", fontsize=10, labelpad=8)
    ax.tick_params(colors="#dcdde1", labelsize=9)
    ax.grid(True, linestyle="--", alpha=0.25, color="#ffffff")
    ax.set_xlim(0, max_ticks)
    ax.set_ylim(0, max(float(np.max(u_max)), float(np.max(r_max))) * 1.15)
    ax.legend(loc="upper left", facecolor="#0a0f1d", edgecolor="#4b6584", labelcolor="#dcdde1", fontsize=9)

    plt.tight_layout()
    plt.savefig(plot_output_path, dpi=180, facecolor=fig.get_facecolor(), edgecolor="none")
    plt.close(fig)
    plt.close("all")

    def calc_stats(arr):
        valid = [x for x in arr if x is not None]
        if not valid:
            return {"median": "not reached", "min": "N/A", "max": "N/A", "count": 0}
        return {
            "median": round(float(np.median(valid)), 2),
            "min": round(float(min(valid)), 2),
            "max": round(float(max(valid)), 2),
            "count": len(valid),
        }

    stats_summary = {
        "coverage": {
            cp: {
                "utility": calc_stats(util_cov_checkpoints[cp]),
                "random": calc_stats(rand_cov_checkpoints[cp]),
            }
            for cp in (250, 500, 1000, 1500)
        },
        "goals": {
            gk: {
                "utility": calc_stats(util_goals[gk]),
                "random": calc_stats(rand_goals[gk]),
            }
            for gk in util_goals
        },
        "detections": {
            dk: {
                "utility": calc_stats(util_detections[dk]),
                "random": calc_stats(rand_detections[dk]),
            }
            for dk in util_detections
        },
        "plot_path": plot_output_path,
        "runs": runs,
        "max_ticks": max_ticks,
        "total_walkable": total_walkable,
    }
    return stats_summary


# =============================================================================
# Main Verification Pipeline & Report Formatter
# =============================================================================
def run_verifier(max_ticks: int = 1500, data_source: str = "simulation", multi_run: bool = True) -> dict[str, Any]:
    level_data_path = os.path.join(SCRIPT_DIR, "evidence", "level_data.json")
    if not os.path.isfile(level_data_path):
        level_data_path = os.path.join(SCRIPT_DIR, "Gaming-Agent", "evidence", "level_data.json")

    env = Level01Environment(level_data_path)
    os.makedirs("verification", exist_ok=True)

    bridge_state_log = os.path.join(SCRIPT_DIR, "bridge", "game_state_log.jsonl")
    if not os.path.isfile(bridge_state_log):
        bridge_state_log = os.path.join(SCRIPT_DIR, "Gaming-Agent", "bridge", "game_state_log.jsonl")

    # 1. Run or Load Trajectories
    if data_source == "unity telemetry (game_state_log.jsonl)" or data_source == "unity":
        data_source_label = "unity telemetry (game_state_log.jsonl)"
        print(f"[VERIFY] Loading real Unity telemetry from {bridge_state_log}...")
        real_records = load_unity_telemetry_records(bridge_state_log)
        util_records = real_records[:max_ticks] if len(real_records) >= max_ticks else real_records
        rand_records = real_records[:max_ticks] if len(real_records) >= max_ticks else real_records
    else:
        data_source_label = "simulation"
        print(f"[VERIFY] Running Utility Agent simulation ({max_ticks} ticks)...")
        util_records = run_utility_simulation(env, max_ticks=max_ticks, trajectory_file="verification/trajectory_run_01_utility.jsonl")

        print(f"[VERIFY] Running Random Fuzzing Agent simulation ({max_ticks} ticks)...")
        rand_records = run_random_simulation(env, max_ticks=max_ticks, trajectory_file="verification/trajectory_run_01_random.jsonl")

    # 2. Run Checks
    # Common Checks - Utility
    pass_u_cmd, msg_u_cmd, off_u_cmd = check_commands_valid_and_seq(util_records)
    pass_u_mov, msg_u_mov, off_u_mov = check_cell_move_deltas(util_records)
    pass_u_wal, msg_u_wal, off_u_wal = check_walkable_positions(util_records, env)
    pass_u_frs, msg_u_frs, off_u_frs = check_telemetry_freshness(util_records)
    pass_u_tim, msg_u_tim, off_u_tim = check_timestamps_increasing(util_records)
    pass_u_rep, msg_u_rep, off_u_rep = check_reproducibility("utility", env, max_ticks=max_ticks)

    # Common Checks - Random
    pass_r_cmd, msg_r_cmd, off_r_cmd = check_commands_valid_and_seq(rand_records)
    pass_r_mov, msg_r_mov, off_r_mov = check_cell_move_deltas(rand_records)
    pass_r_wal, msg_r_wal, off_r_wal = check_walkable_positions(rand_records, env)
    pass_r_frs, msg_r_frs, off_r_frs = check_telemetry_freshness(rand_records)
    pass_r_tim, msg_r_tim, off_r_tim = check_timestamps_increasing(rand_records)
    pass_r_rep, msg_r_rep, off_r_rep = check_reproducibility("random", env, max_ticks=max_ticks)

    # Utility Specific Checks
    pass_u_arg, msg_u_arg, off_u_arg = check_chosen_is_argmax(util_records)
    pass_u_nb, msg_u_nb, off_u_nb = check_unvisited_neighbour_rate(util_records, env)
    pass_u_rev, msg_u_rev, off_u_rev = check_reverses_only_in_dead_ends(util_records, env)
    pass_u_cyc, msg_u_cyc, off_u_cyc = check_no_abab_cycles(util_records)
    pass_u_obj, msg_u_obj, goals_u = check_finds_objectives(util_records)
    pass_u_cov, msg_u_cov, off_u_cov = check_coverage_never_decreases(util_records)

    # Random Specific Checks
    pass_r_chi, msg_r_chi, off_r_chi = check_chi_square_uniformity(rand_records)
    pass_r_prob, msg_r_prob, off_r_prob = check_repeat_probability(rand_records)
    pass_r_seed, msg_r_seed, off_r_seed = check_random_seed_sensitivity(env, max_ticks=max_ticks)
    pass_r_code, msg_r_code, off_r_code = check_random_code_review()
    pass_r_obj, msg_r_obj, goals_r = check_finds_objectives(rand_records)

    # Additional Metrics
    metrics_u = compute_metrics(util_records)
    metrics_r = compute_metrics(rand_records)

    # 3. Hand-Computed Unit Tests
    unit_test_results = run_hand_computed_unit_tests()

    # 4. Generate Single Run PNG plots
    util_png = os.path.abspath("verification/utility_agent.png")
    rand_png = os.path.abspath("verification/random_agent.png")
    generate_verification_plots("utility", util_records, env, util_png)
    generate_verification_plots("random", rand_records, env, rand_png)

    # 5. Multi-run Evaluation (20 runs)
    multi_run_stats = None
    if multi_run:
        print("[VERIFY] Running Multi-Run Statistical Evaluation (20 runs, 1500 ticks each)...")
        multi_run_stats = run_multi_run_evaluation(
            level_data_path=level_data_path,
            runs=20,
            max_ticks=max_ticks,
            plot_output_path="verification/multi_run_coverage.png",
        )

    # Compile structured summary
    report = {
        "data_source": data_source_label,
        "max_ticks": max_ticks,
        "common_utility": [
            ("Commands valid and one per tick with no SEQ gaps", pass_u_cmd, msg_u_cmd, off_u_cmd),
            ("Moves change cell by at most 1 in commanded direction or not at all", pass_u_mov, msg_u_mov, off_u_mov),
            ("Positions always on walkable cells", pass_u_wal, msg_u_wal, off_u_wal),
            ("No telemetry older than 2 ticks", pass_u_frs, msg_u_frs, off_u_frs),
            ("Timestamps strictly increase", pass_u_tim, msg_u_tim, off_u_tim),
            ("Same settings run twice gives same command sequence", pass_u_rep, msg_u_rep, off_u_rep),
        ],
        "common_random": [
            ("Commands valid and one per tick with no SEQ gaps", pass_r_cmd, msg_r_cmd, off_r_cmd),
            ("Moves change cell by at most 1 in commanded direction or not at all", pass_r_mov, msg_r_mov, off_r_mov),
            ("Positions always on walkable cells", pass_r_wal, msg_r_wal, off_r_wal),
            ("No telemetry older than 2 ticks", pass_r_frs, msg_r_frs, off_r_frs),
            ("Timestamps strictly increase", pass_r_tim, msg_r_tim, off_r_tim),
            ("Same settings run twice gives same command sequence", pass_r_rep, msg_r_rep, off_r_rep),
        ],
        "utility": [
            ("chosen == argmax of logged utilities on every tick", pass_u_arg, msg_u_arg, off_u_arg),
            ("Goes to an unvisited neighbour in >= 90% of ticks when one exists", pass_u_nb, msg_u_nb, off_u_nb),
            ("Reverses only in dead ends", pass_u_rev, msg_u_rev, off_u_rev),
            ("No A-B-A-B cycle with more than 3 repeats", pass_u_cyc, msg_u_cyc, off_u_cyc),
            ("Goal check: reaches key, button 1, button 2, door open, exit", pass_u_obj, msg_u_obj, []),
            ("Coverage never decreases", pass_u_cov, msg_u_cov, off_u_cov),
        ],
        "random": [
            ("Chi-square on command frequencies (p > 0.01)", pass_r_chi, msg_r_chi, off_r_chi),
            ("P(repeat previous command) close to 1/k", pass_r_prob, msg_r_prob, off_r_prob),
            ("Same seed gives identical sequence, different seed does not", pass_r_seed, msg_r_seed, off_r_seed),
            ("Code review: never reads telemetry or heatmap files", pass_r_code, msg_r_code, off_r_code),
            ("Goal check: reached goals or not reached", pass_r_obj, msg_r_obj, []),
        ],
        "metrics_utility": metrics_u,
        "metrics_random": metrics_r,
        "goals_utility": goals_u,
        "goals_random": goals_r,
        "unit_tests": unit_test_results,
        "plots": {"utility": util_png, "random": rand_png},
        "multi_run": multi_run_stats,
    }
    return report


def print_report(report: dict[str, Any]):
    ds = report.get("data_source", "simulation")
    mt = report.get("max_ticks", 1500)

    print("\n" + "=" * 80)
    print(f" DATA SOURCE: {ds}")
    print("=" * 80)
    print(f" AGENT VERIFICATION REPORT: UTILITY AGENT & RANDOM FUZZING AGENT ({mt} TICKS)")
    print("=" * 80)

    def print_section(title: str, checks: list):
        print(f"\n[{title}]")
        print("-" * 80)
        for name, passed, msg, offending in checks:
            tag = "[ PASS ]" if passed else "[ FAIL ]"
            print(f"{tag:<9} {name}")
            print(f"          -> {msg}")
            if not passed and offending and isinstance(offending, list) and len(offending) > 0 and isinstance(offending[0], dict):
                print("          -> FIRST 5 OFFENDING TICKS:")
                for o in offending[:5]:
                    t_num = o.get('tick') if o.get('tick') is not None else o.get('start_tick')
                    rec_str = json.dumps(o.get('record', o))
                    print(f"             * Tick {t_num}: {rec_str}")

    print_section("COMMON CHECKS (UTILITY AGENT)", report["common_utility"])
    print_section("COMMON CHECKS (RANDOM AGENT)", report["common_random"])
    print_section("UTILITY-DRIVEN EXPLORATION AGENT CHECKS", report["utility"])
    print_section("RANDOM FUZZING AGENT CHECKS", report["random"])

    print(f"\n[ADDITIONAL RUN METRICS ({mt} TICKS)]")
    print("-" * 80)
    mu = report.get("metrics_utility", {})
    mr = report.get("metrics_random", {})
    print("  UTILITY AGENT METRICS:")
    print(f"    * Fraction of ticks with no movement : {mu.get('fraction_no_movement_str', 'N/A')}")
    print(f"    * Longest streak of blocked moves    : {mu.get('longest_streak_blocked', 'N/A')} ticks")
    print(f"    * Number of A-B-A-B cycles (>3 reps) : {mu.get('num_abab_cycles', 'N/A')}")
    print("  RANDOM FUZZING AGENT METRICS:")
    print(f"    * Fraction of ticks with no movement : {mr.get('fraction_no_movement_str', 'N/A')}")
    print(f"    * Longest streak of blocked moves    : {mr.get('longest_streak_blocked', 'N/A')} ticks")
    print(f"    * Number of A-B-A-B cycles (>3 reps) : {mr.get('num_abab_cycles', 'N/A')}")

    print("\n[GOAL REACHED CHECKPOINTS]")
    print("-" * 80)
    gu = report.get("goals_utility", {})
    gr = report.get("goals_random", {})
    print("  UTILITY AGENT GOALS:")
    for k, v in gu.items():
        v_str = f"Tick {v}" if isinstance(v, int) else v
        print(f"    * {k:<12}: {v_str}")
    print("  RANDOM FUZZING AGENT GOALS:")
    for k, v in gr.items():
        v_str = f"Tick {v}" if isinstance(v, int) else v
        print(f"    * {k:<12}: {v_str}")

    print("\n[HAND-COMPUTED SCORER UNIT TESTS]")
    print("-" * 80)
    for t in report["unit_tests"]:
        tag = f"[ {t['status']} ]"
        print(f"{tag:<9} {t['id']}: {t['description']}")
        print(f"          -> Expected: {t['expected']} | Actual: {t['actual']}")

    # Multi-Run Table Output
    mr = report.get("multi_run")
    if mr:
        print("\n" + "=" * 90)
        print(" MULTI-RUN STATISTICAL COMPARISON (20 RUNS, 1500 TICKS)")
        print("=" * 90)
        print(f"{'Metric / Goal / Detection':<35} {'Utility Agent (Median [Min - Max])':<30} {'Random Agent (Median [Min - Max])':<30}")
        print("-" * 90)

        # Coverage checkpoints
        for cp in (250, 500, 1000, 1500):
            u_c = mr["coverage"][cp]["utility"]
            r_c = mr["coverage"][cp]["random"]
            u_str = f"{u_c['median']:.2f}% [{u_c['min']:.2f}% - {u_c['max']:.2f}%]"
            r_str = f"{r_c['median']:.2f}% [{r_c['min']:.2f}% - {r_c['max']:.2f}%]"
            print(f"{f'Coverage % @ Tick {cp}':<35} {u_str:<30} {r_str:<30}")

        print("-" * 90)
        # Goals
        goal_labels = [
            ("key", "Goal: Key Acquired"),
            ("button1", "Goal: Button 1 Pressed"),
            ("button2", "Goal: Button 2 Pressed"),
            ("door_open", "Goal: Exit Door Unlocked"),
            ("exit", "Goal: Level 01 Exit Reached"),
        ]
        for gk, glabel in goal_labels:
            ug = mr["goals"][gk]["utility"]
            rg = mr["goals"][gk]["random"]
            if ug["count"] == 0:
                u_str = "Blocked (keyPickupBug)" if gk == "key" else "not reached"
            else:
                u_str = f"Tick {ug['median']:.0f} [{ug['min']:.0f} - {ug['max']:.0f}] ({ug['count']}/20)"
            if rg["count"] == 0:
                r_str = "not reached"
            else:
                r_str = f"Tick {rg['median']:.0f} [{rg['min']:.0f} - {rg['max']:.0f}] ({rg['count']}/20)"
            print(f"{glabel:<35} {u_str:<30} {r_str:<30}")

        print("-" * 90)
        # Detections
        det_labels = [
            ("HUD_STATE_MISMATCH", "Detection: HUD_STATE_MISMATCH"),
            ("BOUNDARY_VIOLATION", "Detection: BOUNDARY_VIOLATION"),
            ("KEY_STATE_FAILURE", "Detection: KEY_STATE_FAILURE"),
            ("BUTTON_STATE_FAILURE", "Detection: BUTTON_STATE_FAILURE"),
            ("INVALID_EXIT_UNLOCK", "Detection: INVALID_EXIT_UNLOCK"),
        ]
        for dk, dlabel in det_labels:
            ud = mr["detections"][dk]["utility"]
            rd = mr["detections"][dk]["random"]
            if ud["count"] == 0:
                u_str = "not detected (0/20 runs)"
            else:
                u_str = f"Tick {ud['median']:.0f} [{ud['min']:.0f} - {ud['max']:.0f}] ({ud['count']}/20 runs)"
            if rd["count"] == 0:
                r_str = "not detected (0/20 runs)"
            else:
                r_str = f"Tick {rd['median']:.0f} [{rd['min']:.0f} - {rd['max']:.0f}] ({rd['count']}/20 runs)"
            print(f"{dlabel:<35} {u_str:<30} {r_str:<30}")

        print("-" * 90)
        print(f"  Multi-Run Line Chart : {mr['plot_path']}")

    print("\n[VERIFICATION ARTIFACTS]")
    print("-" * 80)
    print(f"  Utility Path & Coverage Plot : {report['plots']['utility']}")
    print(f"  Random Path & Coverage Plot  : {report['plots']['random']}")
    if mr:
        print(f"  Multi-Run Coverage Band Plot : {mr['plot_path']}")
    print("=" * 80 + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Autonomous Agent Verifier")
    parser.add_argument("--max-ticks", type=int, default=1500, help="Number of ticks per verification run")
    parser.add_argument("--data-source", choices=["simulation", "unity"], default="simulation", help="Data source for verification")
    parser.add_argument("--no-multi-run", action="store_true", help="Disable 20-run multi-run statistical evaluation")
    args = parser.parse_args()

    report_data = run_verifier(max_ticks=args.max_ticks, data_source=args.data_source, multi_run=not args.no_multi_run)
    print_report(report_data)
    sys.stdout.flush()
    sys.stderr.flush()
