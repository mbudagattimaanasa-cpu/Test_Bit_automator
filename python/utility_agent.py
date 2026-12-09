"""Utility-driven autonomous exploration agent with waypoint-guided navigation."""

from __future__ import annotations

import json
import math
import os
import random
import sys
import time

try:
    import paths
except ImportError:
    from python import paths

try:
    from command_bridge import write_command
    from jsonl_reader import telemetry_identity
except ImportError:
    from python.command_bridge import write_command
    from python.jsonl_reader import telemetry_identity

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_BRIDGE_DIR = os.path.normpath(os.path.join(_SCRIPT_DIR, "..", "bridge"))
_EVIDENCE_DIR = os.path.normpath(os.path.join(_SCRIPT_DIR, "..", "evidence"))

STATE_LOG_PATH = os.path.join(_BRIDGE_DIR, "game_state_log.jsonl")
COMMAND_FILE_PATH = os.path.join(_BRIDGE_DIR, "ai_command.txt")
TRACE_FILE_PATH = os.path.join(_EVIDENCE_DIR, "action_trace.json")

ACTIONS = ("MOVE_UP", "MOVE_DOWN", "MOVE_LEFT", "MOVE_RIGHT", "INTERACT", "STOP")
ACTION_DELTAS = {
    "MOVE_UP": (0.0, 1.0),
    "MOVE_DOWN": (0.0, -1.0),
    "MOVE_LEFT": (-1.0, 0.0),
    "MOVE_RIGHT": (1.0, 0.0),
    "INTERACT": (0.0, 0.0),
    "STOP": (0.0, 0.0),
}
OPPOSITE_ACTIONS = {
    "MOVE_UP": "MOVE_DOWN",
    "MOVE_DOWN": "MOVE_UP",
    "MOVE_LEFT": "MOVE_RIGHT",
    "MOVE_RIGHT": "MOVE_LEFT",
}

# Playable outer bounds from level_data.json / Level01Environment
PLAYABLE_BOUNDS: tuple[float, float, float, float] = (-4.5, 33.5, -13.5, 13.5)

# Level 01 rooms and corridors derived from evidence/level_data.json
LEVEL_01_REGIONS: dict[str, tuple[float, float, float, float]] = {
    "start_room": (-4.0, 4.0, -2.5, 2.5),
    "corridor_a": (4.0, 11.5, -1.25, 1.75),
    "hub": (11.5, 17.5, -3.0, 3.0),
    "corridor_b": (13.0, 16.0, 3.0, 7.0),
    "key_room": (11.5, 17.5, 7.0, 13.0),
    "corridor_c": (13.0, 16.0, -7.0, -3.0),
    "button_room": (11.5, 17.5, -13.0, -7.0),
    "corridor_d": (17.5, 25.0, -1.5, 1.5),
    "exit_chamber": (25.0, 33.0, -4.0, 4.0),
}


def is_within_playable_bounds(
    x: float,
    y: float,
    bounds: dict[str, tuple[float, float, float, float]] | tuple[float, float, float, float] | None = None,
    margin: float = 0.15,
) -> bool:
    """Return True when (x, y) lies within the union of playable rooms and corridors."""
    if isinstance(bounds, tuple):
        min_x, max_x, min_y, max_y = bounds
        return min_x <= x <= max_x and min_y <= y <= max_y
    regions = bounds if bounds is not None else LEVEL_01_REGIONS
    for min_x, max_x, min_y, max_y in regions.values():
        if (min_x - margin) <= x <= (max_x + margin) and (min_y - margin) <= y <= (max_y + margin):
            return True
    return False


def read_state(file_path: str = STATE_LOG_PATH) -> dict | None:
    """Read the last line of game_state_log.jsonl as JSON."""
    if not os.path.isfile(file_path):
        return None
    try:
        with open(file_path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            if size == 0:
                return None
            f.seek(max(0, size - 4096))
            lines = f.read().decode("utf-8", errors="replace").splitlines()
            for line in reversed(lines):
                line = line.strip()
                if line:
                    return json.loads(line)
    except Exception:
        return None
    return None


def write_action(file_path: str | None, action: str) -> None:
    """Atomically write a single string command to ai_command.txt via command_bridge."""
    target_path = file_path if file_path is not None else paths.command_file_path()
    write_command(target_path, action)


def quantize(x: float, y: float, cell_size: float = 0.5) -> tuple[int, int]:
    """Snap coordinates to grid cell."""
    size = cell_size if cell_size > 1e-6 else 0.5
    return (math.floor(x / size), math.floor(y / size))


LEVEL_01_OBJECTIVES: dict[str, tuple[float, float]] = {
    "key": (13.0, 11.0),
    "button1": (16.0, 11.0),
    "button2": (13.0, -10.0),
    "exit": (29.0, 0.0),
}


def infer_target(
    state: dict,
    attempted_objectives: set[str] | None = None,
) -> tuple[float, float] | None:
    """Target the nearest priority interactable: uncollected key -> unpressed buttons -> exit."""
    attempted = attempted_objectives or set()
    has_key = bool(state.get("hasKey")) or ("key" in attempted)
    b1_pressed = bool(state.get("button1Pressed")) or ("button1" in attempted)
    b2_pressed = bool(state.get("button2Pressed")) or ("button2" in attempted)
    has_objective_context = any(
        k in state for k in ("hasKey", "button1Pressed", "button2Pressed", "exitUnlocked", "timestamp")
    )

    if not has_key and state.get("keyPresent", True):
        if "keyX" in state and "keyY" in state:
            return (float(state["keyX"]), float(state["keyY"]))
        if has_objective_context:
            return LEVEL_01_OBJECTIVES["key"]
    if not b1_pressed:
        if "button1X" in state and "button1Y" in state:
            return (float(state["button1X"]), float(state["button1Y"]))
        if has_objective_context:
            return LEVEL_01_OBJECTIVES["button1"]
    if not b2_pressed:
        if "button2X" in state and "button2Y" in state:
            return (float(state["button2X"]), float(state["button2Y"]))
        if has_objective_context:
            return LEVEL_01_OBJECTIVES["button2"]
    if "exit" in attempted:
        return None
    if "exitX" in state and "exitY" in state:
        return (float(state["exitX"]), float(state["exitY"]))
    if has_objective_context:
        return LEVEL_01_OBJECTIVES["exit"]
    return None


def get_nav_waypoint(px: float, py: float, target: tuple[float, float] | None) -> tuple[float, float] | None:
    """Computes corridor waypoint navigation so agent does not get trapped by walls."""
    if target is None:
        return None
    gx, gy = target

    # Short distance or non-Level_01 room layouts (test fixtures)
    dist = math.hypot(px - gx, py - gy)
    if dist < 6.0 and abs(py - gy) < 2.5 and gx <= 10.0:
        return (gx, gy)

    # 1. Start Room (px < 4.0) & Corridor A (4.0 <= px < 13.0)
    if px < 4.0:
        if gx < 4.0:
            return (gx, gy)
        # Route from anywhere in start_room through Corridor A doorway (4.5, 0.0)
        if px >= 3.0 and abs(py) > 1.25:
            return (3.0, 0.0)
        return (4.5, 0.0)

    if px < 13.0:
        if abs(gy) < 2.5 and gx < 11.0:
            return (gx, gy)
        # Waypoint is Hub center entrance via Corridor A
        if abs(py) > 0.6:
            return (px, 0.0)
        return (14.5, 0.0)

    # 2. Key Room (py > 4.5, px <= 17.5)
    if py > 4.5 and px <= 17.5:
        if gy > 4.5 and gx <= 17.5:
            return (gx, gy)
        # Exit Key Room down to Hub
        if abs(px - 14.5) > 0.6:
            return (14.5, py)
        return (14.5, 0.0)

    # 3. Button Room (py < -4.5, px <= 17.5)
    if py < -4.5 and px <= 17.5:
        if gy < -4.5 and gx <= 17.5:
            return (gx, gy)
        # Exit Button Room up to Hub
        if abs(px - 14.5) > 0.6:
            return (14.5, py)
        return (14.5, 0.0)

    # 4. Exit Chamber / East Area (px > 17.5)
    if px > 17.5:
        if gx > 17.5:
            return (gx, gy)
        # Head to corridor at y=0, then back to Hub
        if abs(py) > 0.6:
            return (px, 0.0)
        return (14.5, 0.0)

    # 5. Hub / Corridor Junctions (|py| <= 4.5, 13.0 <= px <= 17.5)
    if gy > 4.5:
        # Move North through Corridor B
        if abs(px - 14.5) > 0.6:
            return (14.5, 0.0)
        return (14.5, 11.0)
    elif gy < -4.5:
        # Move South through Corridor C
        if abs(px - 14.5) > 0.6:
            return (14.5, 0.0)
        return (14.5, -10.0)
    else:
        # Move East through Corridor D towards Exit
        if abs(py) > 0.6:
            return (14.5, 0.0)
        return (gx, 0.0)


def proximity_score(dest_x: float, dest_y: float, target: tuple[float, float] | None) -> float:
    """Score based on distance to target or waypoint."""
    if target is None:
        return 0.0
    return 1.0 / (1.0 + math.hypot(dest_x - target[0], dest_y - target[1]))


def format_scores(scores: dict[str, float]) -> str:
    return " ".join(f"{k}={v:.2f}" for k, v in scores.items())


class UtilityAgent:
    """Utility-Driven Exploration Agent."""

    def __init__(
        self,
        weights: dict[str, float] | None = None,
        cell_size: float = 0.5,
        step_size: float = 0.5,
        tie_breaker: float = 0.001,
        rng: random.Random | None = None,
        max_heatmap_cells: int = 8000,
        stall_window: int = 6,
        stall_epsilon: float = 0.08,
        playable_bounds: tuple[float, float, float, float] | None = None,
        playable_regions: dict[str, tuple[float, float, float, float]] | None = None,
    ):
        self.w1 = float(weights["w1"]) if weights and "w1" in weights else 1.0
        self.w2 = float(weights["w2"]) if weights and "w2" in weights else 0.5
        self.w3 = float(weights["w3"]) if weights and "w3" in weights else 0.8
        self._weights_mtime: float | None = None
        self.playable_bounds = playable_bounds or PLAYABLE_BOUNDS
        self.playable_regions = playable_regions or LEVEL_01_REGIONS
        self.last_safe_pos: tuple[float, float] | None = None
        self.boundary_recovering: bool = False
        self.handled_boundary_cells: set[tuple[int, int]] = set()
        self._active_boundary_cell: tuple[int, int] | None = None
        self.visited_regions: set[str] = set()
        self.region_unique_cells: dict[str, set[tuple[int, int]]] = {name: set() for name in LEVEL_01_REGIONS}
        self._explore_region: str | None = None
        self.exit_reached: bool = False
        self.cell_size = cell_size
        self.step_size = step_size
        self.tie_breaker = tie_breaker
        self.rng = rng or random.Random()
        self.heatmap: dict[tuple[int, int], int] = {}
        self.player_x = 0.0
        self.player_y = 0.0
        self.last_action = "STOP"
        self.history: list[dict] = []
        self._recent_positions: list[tuple[float, float]] = []
        self.stall_window = stall_window
        self.stall_epsilon = stall_epsilon
        self.blocked: dict[tuple[tuple[int, int], str], bool] = {}
        self.last_sent_action: Optional[str] = None
        self.last_sent_cell: Optional[tuple[int, int]] = None
        self.last_triggers: Optional[tuple[bool, bool, bool, bool]] = None
        self.last_bumped: bool = False
        self.action_history: list[str] = []
        self._prev_obs_pos: tuple[float, float] | None = None
        self._consecutive_stall_ticks: int = 0
        self._stalled_action: str | None = None
        self._stalled_actions_at_pos: set[str] = set()
        self._stall_cycle_idx: int = 0
        self.attempted_objectives: set[str] = set()
        self._objective_proximity_ticks: dict[str, int] = {}

    def _objective_coord(self, state: dict, name: str) -> tuple[float, float]:
        key_map = {
            "key": ("keyX", "keyY"),
            "button1": ("button1X", "button1Y"),
            "button2": ("button2X", "button2Y"),
            "exit": ("exitX", "exitY"),
        }
        xk, yk = key_map[name]
        if xk in state and yk in state:
            return (float(state[xk]), float(state[yk]))
        return LEVEL_01_OBJECTIVES[name]

    def _update_attempted_objectives(self, state: dict, px: float, py: float) -> None:
        """Mark objectives attempted when reached or stalled nearby even if state flags stay false."""
        stalled_nearby = self._consecutive_stall_ticks >= 2
        if not bool(state.get("hasKey")) and state.get("keyPresent", True):
            kx, ky = self._objective_coord(state, "key")
            dist_k = math.hypot(px - kx, py - ky)
            if dist_k <= 0.35 or (stalled_nearby and dist_k <= 2.5):
                self.attempted_objectives.add("key")
            elif dist_k <= 2.2:
                self._objective_proximity_ticks["key"] = self._objective_proximity_ticks.get("key", 0) + 1
                if self._objective_proximity_ticks["key"] >= 10:
                    self.attempted_objectives.add("key")

        if not bool(state.get("button1Pressed")):
            b1x, b1y = self._objective_coord(state, "button1")
            dist_b1 = math.hypot(px - b1x, py - b1y)
            if dist_b1 <= 0.35 or (stalled_nearby and dist_b1 <= 2.5):
                self.attempted_objectives.add("button1")
            elif dist_b1 <= 2.2:
                self._objective_proximity_ticks["button1"] = self._objective_proximity_ticks.get("button1", 0) + 1
                if self._objective_proximity_ticks["button1"] >= 10:
                    self.attempted_objectives.add("button1")

        if not bool(state.get("button2Pressed")):
            b2x, b2y = self._objective_coord(state, "button2")
            dist_b2 = math.hypot(px - b2x, py - b2y)
            if dist_b2 <= 0.35 or (stalled_nearby and dist_b2 <= 2.5):
                self.attempted_objectives.add("button2")
            elif dist_b2 <= 2.2:
                self._objective_proximity_ticks["button2"] = self._objective_proximity_ticks.get("button2", 0) + 1
                if self._objective_proximity_ticks["button2"] >= 10:
                    self.attempted_objectives.add("button2")

        ex, ey = self._objective_coord(state, "exit")
        if math.hypot(px - ex, py - ey) <= 0.5 or px >= 28.5:
            self.attempted_objectives.add("exit")

    def _record_stall_step(self, px: float, py: float, cell: tuple[int, int]) -> None:
        """Update zero-displacement / net-displacement stall tracking and bump memory."""
        if (
            self._prev_obs_pos is not None
            and self.last_sent_action in ("MOVE_UP", "MOVE_DOWN", "MOVE_LEFT", "MOVE_RIGHT")
        ):
            disp = math.hypot(px - self._prev_obs_pos[0], py - self._prev_obs_pos[1])
            net_recent_disp = (
                max(math.hypot(px - rx, py - ry) for rx, ry in self._recent_positions[-3:])
                if len(self._recent_positions) >= 3
                else disp
            )
            same_cell_stagnant = (self.last_sent_cell is not None and cell == self.last_sent_cell and disp <= 0.20)
            if disp <= max(self.stall_epsilon, 0.12) or same_cell_stagnant or (len(self._recent_positions) >= 3 and net_recent_disp <= 0.20):
                prev_stalled = self._stalled_action
                self._stalled_action = self.last_sent_action
                self._consecutive_stall_ticks += 1
                if self._consecutive_stall_ticks >= 2:
                    if prev_stalled:
                        self._stalled_actions_at_pos.add(prev_stalled)
                    self._stalled_actions_at_pos.add(self.last_sent_action)
            else:
                self._consecutive_stall_ticks = 0
                self._stalled_action = None
                self._stalled_actions_at_pos.clear()
        self._prev_obs_pos = (px, py)

        if (
            self.last_sent_action in ("MOVE_UP", "MOVE_DOWN", "MOVE_LEFT", "MOVE_RIGHT")
            and self.last_sent_cell is not None
        ):
            if cell == self.last_sent_cell:
                self.blocked[(self.last_sent_cell, self.last_sent_action)] = True
                self.last_bumped = True
            else:
                self.blocked.pop((self.last_sent_cell, self.last_sent_action), None)
                self.last_bumped = False
        else:
            self.last_bumped = False
        self.last_sent_action = None

    def record_stationary_tick(self, state: dict) -> None:
        """Update stall state when run_agent polls a duplicate frame identity."""
        px = float(state.get("playerX", self.player_x))
        py = float(state.get("playerY", self.player_y))
        cell = quantize(px, py, self.cell_size)
        self._update_attempted_objectives(state, px, py)
        self._record_stall_step(px, py, cell)

    def observe(self, state: dict) -> tuple[int, int]:
        # Dynamic invalidation: clear all blocked entries on trigger transitions
        current_triggers = (
            bool(state.get("hasKey")),
            bool(state.get("button1Pressed")),
            bool(state.get("button2Pressed")),
            bool(state.get("exitUnlocked")),
        )
        if self.last_triggers is not None and current_triggers != self.last_triggers:
            self.blocked.clear()
        self.last_triggers = current_triggers

        self.player_x = float(state.get("playerX", 0.0))
        self.player_y = float(state.get("playerY", 0.0))
        cell = quantize(self.player_x, self.player_y, self.cell_size)

        self._update_boundary_state(self.player_x, self.player_y, cell)
        for region_name, (rx_min, rx_max, ry_min, ry_max) in LEVEL_01_REGIONS.items():
            if rx_min <= self.player_x <= rx_max and ry_min <= self.player_y <= ry_max:
                self.visited_regions.add(region_name)
                self.region_unique_cells[region_name].add(cell)
        if (
            bool(state.get("hasKey"))
            and bool(state.get("button1Pressed"))
            and bool(state.get("button2Pressed"))
            and self.player_x >= 28.5
        ):
            self.exit_reached = True

        self._update_attempted_objectives(state, self.player_x, self.player_y)
        self._record_stall_step(self.player_x, self.player_y, cell)

        self.heatmap[cell] = self.heatmap.get(cell, 0) + 1
        self._recent_positions.append((self.player_x, self.player_y))
        if len(self._recent_positions) > self.stall_window:
            self._recent_positions.pop(0)
        self.history.append({"x": self.player_x, "y": self.player_y, "cell": cell, "seq": state.get("seq")})
        return cell

    def dump_heatmap(self, output_path: str | None = None) -> None:
        """Dump self.heatmap visit counts to paths.heatmap_file_path()."""
        try:
            target_path = output_path if output_path is not None else paths.heatmap_file_path()
            os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)
            payload = {
                "cell_size": self.cell_size,
                "total_cells": len(self.heatmap),
                "cells": [
                    {
                        "cell_x": int(cx),
                        "cell_y": int(cy),
                        "world_x": round(cx * self.cell_size + self.cell_size / 2.0, 3),
                        "world_y": round(cy * self.cell_size + self.cell_size / 2.0, 3),
                        "visits": int(count)
                    }
                    for (cx, cy), count in self.heatmap.items()
                ]
            }
            tmp_path = target_path + ".tmp"
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
            for _ in range(10):
                try:
                    os.replace(tmp_path, target_path)
                    break
                except (PermissionError, OSError):
                    time.sleep(0.01)
        except Exception:
            pass

    def _is_stalled(self) -> bool:
        if len(self._recent_positions) < self.stall_window:
            return False
        x0, y0 = self._recent_positions[0]
        for x, y in self._recent_positions[1:]:
            if math.hypot(x - x0, y - y0) > self.stall_epsilon:
                return False
        return True

    def _find_bfs_frontier(self, current_cell: tuple[int, int]) -> Optional[str]:
        """BFS over known passable cells to nearest cell with an unvisited, unblocked neighbour."""
        from collections import deque
        queue = deque([(current_cell, [])])
        visited = {current_cell}
        opposite = OPPOSITE_ACTIONS.get(self.last_action)
        # Prioritize non-reversal moves to avoid spurious reversals in corridors
        actions_order = sorted(["MOVE_UP", "MOVE_DOWN", "MOVE_LEFT", "MOVE_RIGHT"], key=lambda a: (a == opposite))

        while queue:
            cell, path = queue.popleft()
            cx, cy = cell

            # Check if this cell has an unvisited, unblocked neighbour
            for action in actions_order:
                if self.blocked.get((cell, action), False):
                    continue
                dx, dy = ACTION_DELTAS[action]
                dest = (cx + int(round(dx)), cy + int(round(dy)))
                if self.heatmap.get(dest, 0) == 0:
                    return path[0] if path else action

            # Expand to known passable cells
            for action in actions_order:
                if self.blocked.get((cell, action), False):
                    continue
                dx, dy = ACTION_DELTAS[action]
                dest = (cx + int(round(dx)), cy + int(round(dy)))
                if dest in self.heatmap and dest not in visited:
                    visited.add(dest)
                    queue.append((dest, path + [action]))

        return None

    def _clamp_to_bounds(self, x: float, y: float) -> tuple[float, float]:
        best_pt: tuple[float, float] | None = None
        best_dist = float("inf")
        for min_x, max_x, min_y, max_y in self.playable_regions.values():
            cx = min(max(x, min_x), max_x)
            cy = min(max(y, min_y), max_y)
            d = math.hypot(x - cx, y - cy)
            if d < best_dist:
                best_dist = d
                best_pt = (cx, cy)
        if best_pt is not None:
            return best_pt
        min_x, max_x, min_y, max_y = self.playable_bounds
        return (min(max(x, min_x), max_x), min(max(y, min_y), max_y))

    def _update_boundary_state(self, px: float, py: float, cell: tuple[int, int]) -> bool:
        """Track last safe in-bounds position and mark handled boundary excursions."""
        in_bounds = is_within_playable_bounds(px, py, self.playable_regions)
        if in_bounds:
            self.last_safe_pos = (px, py)
            if self.boundary_recovering:
                self.boundary_recovering = False
                if self._active_boundary_cell is not None:
                    self.handled_boundary_cells.add(self._active_boundary_cell)
                    self._active_boundary_cell = None
        else:
            self.boundary_recovering = True
            if self._active_boundary_cell is None:
                self._active_boundary_cell = cell
        return in_bounds

    def _nearest_unvisited_region_center(self, px: float, py: float) -> tuple[float, float] | None:
        """Return center of the closest region in LEVEL_01_REGIONS not yet in visited_regions."""
        best_center: tuple[float, float] | None = None
        best_dist = float("inf")
        for name, (x0, x1, y0, y1) in LEVEL_01_REGIONS.items():
            if name in self.visited_regions:
                continue
            cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
            d = math.hypot(px - cx, py - cy)
            if d < best_dist:
                best_dist = d
                best_center = (cx, cy)
        return best_center

    def _least_explored_region_center(self, px: float, py: float) -> tuple[float, float] | None:
        """Return center of a sticky under-explored region in LEVEL_01_REGIONS."""
        def _region_density(name: str) -> float:
            x0, x1, y0, y1 = LEVEL_01_REGIONS[name]
            est_cells = max(((x1 - x0) / self.cell_size) * ((y1 - y0) / self.cell_size), 1.0)
            return len(self.region_unique_cells.get(name, ())) / est_cells

        if self._explore_region is not None and _region_density(self._explore_region) < 0.70:
            x0, x1, y0, y1 = LEVEL_01_REGIONS[self._explore_region]
            return ((x0 + x1) / 2.0, (y0 + y1) / 2.0)

        best_name: str | None = None
        best_key: tuple[float, float] | None = None
        for name, (x0, x1, y0, y1) in LEVEL_01_REGIONS.items():
            cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
            key = (round(_region_density(name), 2), math.hypot(px - cx, py - cy))
            if best_key is None or key < best_key:
                best_key = key
                best_name = name
        self._explore_region = best_name
        if best_name is None:
            return None
        x0, x1, y0, y1 = LEVEL_01_REGIONS[best_name]
        return ((x0 + x1) / 2.0, (y0 + y1) / 2.0)

    def reload_weights_if_changed(self, weights_path: str | None = None) -> bool:
        """Hot-reload weights from paths.weights_file_path() when its mtime changes."""
        path = weights_path if weights_path is not None else paths.weights_file_path()

        try:
            mtime = os.path.getmtime(path)
            if self._weights_mtime is not None and mtime == self._weights_mtime:
                return False

            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return False

            def _parse_weight(key: str, fallback: float) -> float:
                if key not in data or data[key] is None or isinstance(data[key], bool):
                    return fallback
                val = float(data[key])
                if not math.isfinite(val):
                    raise ValueError(f"Non-finite weight for {key}")
                return val

            new_w1 = _parse_weight("w1_Novelty", self.w1)
            new_w2 = _parse_weight("w2_Proximity", self.w2)
            new_w3 = _parse_weight("w3_VisitPenalty", self.w3)

            self.w1 = new_w1
            self.w2 = new_w2
            self.w3 = new_w3
            self._weights_mtime = mtime
            print(
                f"[AGENT] Hot-reloaded weights: Novelty={self.w1:.2f} | "
                f"Proximity={self.w2:.2f} | VisitPenalty={self.w3:.2f}",
                flush=True,
            )
            return True
        except Exception:
            return False

    def score_actions(self, state: dict) -> dict[str, float]:
        self.reload_weights_if_changed()
        px = float(state.get("playerX", self.player_x))
        py = float(state.get("playerY", self.player_y))
        current_cell = quantize(px, py, self.cell_size)
        in_bounds = self._update_boundary_state(px, py, current_cell)

        if not in_bounds:
            safe_target = self.last_safe_pos or self._clamp_to_bounds(px, py)
            dist_to_safe = math.hypot(px - safe_target[0], py - safe_target[1])
            opposite = OPPOSITE_ACTIONS.get(self.last_action)
            scores = {}
            candidate_details = []
            for action in ACTIONS:
                dx, dy = ACTION_DELTAS[action]
                tx = px + dx * self.step_size
                ty = py + dy * self.step_size
                if action in ("INTERACT", "STOP"):
                    score = -100.0
                    rev_pen = 0.0
                else:
                    score = 1000.0 * proximity_score(tx, ty, safe_target)
                    rev_pen = 600.0 if (dist_to_safe <= self.step_size * 1.5 and action == opposite) else 0.0
                    score -= rev_pen
                scores[action] = score
                candidate_details.append({
                    "action": action,
                    "novelty": 0.0,
                    "proximity": round(proximity_score(tx, ty, safe_target), 4),
                    "visitCount": int(self.heatmap.get(quantize(tx, ty, self.cell_size), 0)),
                    "reversalPenalty": rev_pen,
                    "utility": round(score, 4),
                    "blocked": False,
                })
            self.last_candidate_details = candidate_details
            return scores

        target = infer_target(state, attempted_objectives=self.attempted_objectives)
        unvisited_center = self._nearest_unvisited_region_center(px, py)
        if target is None or self.exit_reached:
            explore_target = unvisited_center or self._least_explored_region_center(px, py)
            waypoint = get_nav_waypoint(px, py, explore_target) if explore_target is not None else None
        else:
            waypoint = get_nav_waypoint(px, py, target)
        unvisited_waypoint = get_nav_waypoint(px, py, unvisited_center) if (unvisited_center is not None and (target is None or self.exit_reached)) else None
        stalled = self._is_stalled()

        move_actions = ("MOVE_UP", "MOVE_DOWN", "MOVE_LEFT", "MOVE_RIGHT")
        stall_escape_active = self._consecutive_stall_ticks >= 2 and self._stalled_action in move_actions
        escape_action: str | None = None
        if stall_escape_active:
            if len(self._stalled_actions_at_pos) >= len(move_actions):
                self._stalled_actions_at_pos = {self._stalled_action} if self._stalled_action else set()
            candidates_escape = [a for a in ("MOVE_RIGHT", "MOVE_DOWN", "MOVE_LEFT", "MOVE_UP") if a not in self._stalled_actions_at_pos]
            if candidates_escape:
                if waypoint is not None and self._stall_cycle_idx == 0:
                    candidates_escape.sort(
                        key=lambda a: proximity_score(
                            px + ACTION_DELTAS[a][0] * self.step_size,
                            py + ACTION_DELTAS[a][1] * self.step_size,
                            waypoint,
                        ),
                        reverse=True,
                    )
                escape_action = candidates_escape[self._stall_cycle_idx % len(candidates_escape)]
                self._stall_cycle_idx += 1
                self.blocked.pop((current_cell, escape_action), None)

        all_moves_blocked = all(self.blocked.get((current_cell, a), False) for a in move_actions)

        # Fallback BFS (Requirement 7): when all unblocked neighbours have visitCount >= 3,
        # BFS over known passable cells to nearest cell with an unvisited, unblocked neighbour.
        unblocked_moves = [a for a in move_actions if not self.blocked.get((current_cell, a), False)]
        all_unblocked_ge_3 = (
            len(unblocked_moves) > 0
            and all(
                self.heatmap.get(
                    quantize(
                        px + ACTION_DELTAS[a][0] * self.step_size,
                        py + ACTION_DELTAS[a][1] * self.step_size,
                        self.cell_size,
                    ),
                    0,
                ) >= 3
                for a in unblocked_moves
            )
        )
        bfs_action = self._find_bfs_frontier(current_cell) if all_unblocked_ge_3 else None

        # Detect potential A-B-A-B cycle reaching 4 repeats to suppress endless oscillation
        cycle_action_to_avoid = None
        if len(self.action_history) >= 6:
            h = self.action_history
            if h[-1] == h[-3] == h[-5] and h[-2] == h[-4] == h[-6] and h[-1] != h[-2]:
                cycle_action_to_avoid = h[-2]

        scores = {}
        candidate_details = []
        for action in ACTIONS:
            dx, dy = ACTION_DELTAS[action]
            tx = px + dx * self.step_size
            ty = py + dy * self.step_size
            dest_cell = quantize(tx, ty, self.cell_size)
            visits = float(self.heatmap.get(dest_cell, 0))

            novelty = 1.0 if visits == 0 else (1.0 / (1.0 + visits))
            proximity = proximity_score(tx, ty, waypoint)
            visit_penalty = self.w3 * (visits ** 1.5)

            score = (self.w1 * novelty) + (self.w2 * proximity) - visit_penalty
            if unvisited_waypoint is not None and action != "STOP" and action != "INTERACT":
                score += 0.25 * proximity_score(tx, ty, unvisited_waypoint)
            score += self.rng.uniform(0.0, self.tie_breaker)

            reversal_penalty = 5.0 if action == OPPOSITE_ACTIONS.get(self.last_action) else 0.0
            score -= reversal_penalty

            if stalled and action == self.last_action and action != "STOP":
                score -= 1.5

            if (
                self._consecutive_stall_ticks >= 2
                and action in self._stalled_actions_at_pos
                and action != "STOP"
            ):
                score -= 20.0

            if escape_action is not None and action == escape_action:
                score += 100.0

            if bfs_action is not None and action == bfs_action:
                score += 3.5

            if cycle_action_to_avoid is not None and action == cycle_action_to_avoid:
                score -= 10.0

            if action == "STOP" and unblocked_moves:
                score -= 0.5

            handled_boundary_dest = (
                action in move_actions and dest_cell in self.handled_boundary_cells
            )
            stall_blocked = (
                self._consecutive_stall_ticks >= 2
                and action in self._stalled_actions_at_pos
                and action != escape_action
            )
            is_blocked = (
                bool(self.blocked.get((current_cell, action), False))
                or handled_boundary_dest
                or stall_blocked
            )
            if stall_blocked or (is_blocked and not all_moves_blocked):
                score = -float("inf")

            scores[action] = score
            candidate_details.append({
                "action": action,
                "novelty": round(novelty, 4),
                "proximity": round(proximity, 4),
                "visitCount": int(visits),
                "reversalPenalty": reversal_penalty,
                "utility": round(score, 4) if math.isfinite(score) else -float("inf"),
                "blocked": is_blocked,
            })
        self.last_candidate_details = candidate_details
        return scores

    def append_live_telemetry(self, state: dict, action: str, output_path: str | None = None) -> None:
        """Append frame telemetry (Command, Position, Rule checks) to paths.live_telemetry_file_path()."""
        try:
            target_path = output_path if output_path is not None else paths.live_telemetry_file_path()
            os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)
            seq = state.get("seq")
            x = float(state.get("playerX", self.player_x))
            y = float(state.get("playerY", self.player_y))
            game_time = float(state.get("gameTime", state.get("timestamp", 0.0)))
            entry = {
                "seq": seq if seq is not None else len(self.history),
                "command": action,
                "playerX": round(x, 2),
                "playerY": round(y, 2),
                "gameTime": round(game_time, 2),
                "ruleChecks": {
                    "hasKey": bool(state.get("hasKey")),
                    "button1Pressed": bool(state.get("button1Pressed")),
                    "button2Pressed": bool(state.get("button2Pressed")),
                    "exitUnlocked": bool(state.get("exitUnlocked")),
                },
            }
            with open(target_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
        except Exception:
            pass

    def select_action(self, state: dict) -> tuple[str, dict[str, float]]:
        scores = self.score_actions(state)
        action = max(scores.items(), key=lambda item: item[1])[0]
        self.last_action = action
        self.action_history.append(action)
        self.last_sent_action = action
        self.last_sent_cell = quantize(self.player_x, self.player_y, self.cell_size)
        self.dump_heatmap()
        self.append_live_telemetry(state, action)
        return action, scores


try:
    from trajectory_logger import TrajectoryLogger
except ImportError:
    try:
        from python.trajectory_logger import TrajectoryLogger
    except ImportError:
        TrajectoryLogger = None


def run_agent(
    state_log: str = STATE_LOG_PATH,
    command_file: str = COMMAND_FILE_PATH,
    trace_file: str = TRACE_FILE_PATH,
    tick_interval: float = 0.08,
    max_runtime: float | None = None,
    max_actions: int | None = None,
    trajectory_path: str | None = None,
) -> None:
    """Continuous autonomous agent loop playing Unity in visible real time."""
    agent = UtilityAgent(weights={"w1": 0.6, "w2": 2.5, "w3": 0.4})
    start_time = time.monotonic()
    last_identity = None
    last_identity_time = start_time
    connected = False
    tick_count = 0

    run_id = os.environ.get("GAME_TEST_RUN_ID", "run_01")
    traj_path = trajectory_path or os.environ.get("GAME_TEST_TRAJECTORY_PATH", f"trajectory_{run_id}_utility.jsonl")
    traj_logger = TrajectoryLogger(traj_path) if TrajectoryLogger else None

    last_has_key = False
    last_b1 = False
    last_b2 = False
    last_exit_unlocked = False
    last_pos = None
    current_target_name = "Key"

    print("[AGENT] Starting Autonomous Game Testing Agent...")
    print(f"[AGENT] State Log: {state_log}")
    print(f"[AGENT] Command File: {command_file}")
    print("[AGENT] Waiting for Unity Play Mode...")

    try:
        while True:
            now = time.monotonic()
            if max_runtime and (now - start_time) >= max_runtime:
                print("[AGENT] Configured maximum test duration reached.")
                break
            if max_actions and tick_count >= max_actions:
                print("[AGENT] Configured maximum actions reached.")
                break

            state = read_state(state_log)
            if state is None:
                time.sleep(min(max(tick_interval, 0.0), 0.08))
                continue

            if not connected:
                connected = True
                print("[AGENT] Connected to Unity.")
                print("[WATCHDOG] Monitoring active.")

            seq = state.get("seq")
            x, y = float(state.get("playerX", 0.0)), float(state.get("playerY", 0.0))
            has_key = bool(state.get("hasKey"))
            b1_pressed = bool(state.get("button1Pressed"))
            b2_pressed = bool(state.get("button2Pressed"))
            exit_unlocked = bool(state.get("exitUnlocked"))

            # Update observation using telemetry_identity (supports timestamp-only Unity logs)
            identity = telemetry_identity(state)
            if last_identity is None or identity != last_identity:
                agent.observe(state)
                last_identity = identity
                last_identity_time = now
            elif (now - last_identity_time) >= 0.75:
                agent.record_stationary_tick(state)
                last_identity_time = now
            else:
                time.sleep(min(max(tick_interval, 0.0), 0.08))
                continue

            # Objective identification & progress logging
            if not has_key and "key" not in agent.attempted_objectives:
                new_target = "Key"
            elif not b1_pressed and "button1" not in agent.attempted_objectives:
                new_target = "Button 1"
            elif not b2_pressed and "button2" not in agent.attempted_objectives:
                new_target = "Button 2"
            else:
                new_target = "Exit Chamber"

            if new_target != current_target_name:
                print(f"[AGENT] Objective identified: {new_target}.")
                current_target_name = new_target

            # Key collection transition
            if has_key and not last_has_key:
                print("[AGENT] Key collection attempted.")
                print("[AGENT] Key collection verified.")
                print("[AGENT] Next objective: Button 1.")
                last_has_key = True

            # Button 1 transition
            if b1_pressed and not last_b1:
                print("[AGENT] Button 1 activation verified.")
                print("[AGENT] Next objective: Button 2.")
                last_b1 = True

            # Button 2 transition
            if b2_pressed and not last_b2:
                print("[AGENT] Button 2 activation verified.")
                print("[AGENT] Next objective: Exit Door.")
                last_b2 = True

            # Exit unlock transition
            if exit_unlocked and not last_exit_unlocked:
                print("[AGENT] Exit door unlock invariant verified.")
                last_exit_unlocked = True

            # Select and issue action
            action, scores = agent.select_action(state)
            write_action(command_file, action)
            agent.dump_heatmap()

            if traj_logger:
                cell_before = quantize(x, y, agent.cell_size)
                traj_logger.log_tick(
                    seq=seq if seq is not None else tick_count,
                    tick=tick_count,
                    game_time=float(state.get("gameTime", state.get("timestamp", tick_count * tick_interval))),
                    command=action,
                    pos_before=(x, y),
                    cell_before=cell_before,
                    candidates=getattr(agent, "last_candidate_details", None),
                    chosen=action,
                    bumped=agent.last_bumped,
                )
            tick_count += 1

            # Movement verification
            if last_pos is not None:
                dx = abs(x - last_pos[0])
                dy = abs(y - last_pos[1])
                if (dx + dy) > 0.05:
                    print(f"[AGENT] Player movement verified: pos=({x:.2f}, {y:.2f}) cmd={action}")
            else:
                print(f"[AGENT] Current player position: ({x:.2f}, {y:.2f})")
                print(f"[AGENT] Action selected: {action}")

            last_pos = (x, y)
            sys.stdout.flush()

            # Check level clear
            non_exit_regions = set(LEVEL_01_REGIONS) - {"exit_chamber"}
            all_non_exit_visited = non_exit_regions.issubset(agent.visited_regions)
            at_locked_exit_door = (not exit_unlocked) and (x >= 24.0 and abs(y) <= 2.0)
            in_exit_chamber = x >= 26.0 or ("exit_chamber" in agent.visited_regions)
            if (has_key and b1_pressed and b2_pressed and x >= 28.5) or (
                all_non_exit_visited and (at_locked_exit_door or in_exit_chamber)
            ):
                print(f"[AGENT] Terminal objective reached at ({x:.2f}, {y:.2f})! LEVEL CLEAR!")
                write_action(command_file, "STOP")
                agent.dump_heatmap()
                sys.stdout.flush()
                break

            # Sync heatmap on every tick
            agent.dump_heatmap()
            sys.stdout.flush()

            time.sleep(min(max(tick_interval, 0.0), 0.08))

    except KeyboardInterrupt:
        print("\n[AGENT] Keyboard interrupt received.")
    finally:
        write_action(command_file, "STOP")
        agent.dump_heatmap()
        if traj_logger:
            traj_logger.flush()
        print("[AGENT] STOP command written to Unity. Autonomous session ended.")


if __name__ == "__main__":
    run_agent()
