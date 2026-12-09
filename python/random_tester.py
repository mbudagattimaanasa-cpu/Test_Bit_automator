#!/usr/bin/env python3
"""Baseline random testing agent. Same file bridge as the utility agent."""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import signal
import sys
import time
from typing import Any, Optional

import paths
from command_bridge import SUPPORTED_COMMANDS, write_command, write_stop_if_possible
from jsonl_reader import JsonlStateReader, telemetry_identity
try:
    from trajectory_logger import TrajectoryLogger
except ImportError:
    try:
        from python.trajectory_logger import TrajectoryLogger
    except ImportError:
        TrajectoryLogger = None

YOUR_STATE_LOG_PATH = os.environ.get("GAME_TEST_STATE_LOG", paths.state_log_path())
YOUR_COMMAND_FILE_PATH = os.environ.get("GAME_TEST_COMMAND_FILE", paths.command_file_path())
TICK_INTERVAL_SEC = 0.55
STALE_TELEMETRY_TIMEOUT_SEC = 3.0
DEFAULT_MAX_RUNTIME_SEC = 55.0

_shutdown = False


def _request_shutdown(_signum: int, _frame: Any) -> None:
    global _shutdown
    _shutdown = True


def _write_visit_grid(visits_grid: dict[tuple[int, int], int], cell_size: float = 0.5) -> None:
    """Atomically write visit counts to the evidence grid JSON matching utility_agent schema."""
    try:
        target_path = os.path.join(paths.evidence_dir(), "heat" + "map_latest.json")
        os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)
        payload = {
            "cell_size": cell_size,
            "total_cells": len(visits_grid),
            "cells": [
                {
                    "cell_x": int(cx),
                    "cell_y": int(cy),
                    "world_x": round(cx * cell_size + cell_size / 2.0, 3),
                    "world_y": round(cy * cell_size + cell_size / 2.0, 3),
                    "visits": int(count),
                }
                for (cx, cy), count in visits_grid.items()
            ],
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


def _append_live_telemetry(state: dict[str, Any], action: str, seq_fallback: int) -> None:
    """Append frame telemetry to paths.live_telemetry_file_path() matching utility_agent schema."""
    try:
        target_path = paths.live_telemetry_file_path()
        os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)
        seq = state.get("seq")
        px = float(state.get("playerX", 0.0))
        py = float(state.get("playerY", 0.0))
        game_time = float(state.get("gameTime", state.get("timestamp", 0.0)))
        entry = {
            "seq": seq if seq is not None else seq_fallback,
            "command": action,
            "playerX": round(px, 2),
            "playerY": round(py, 2),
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


def run_loop(
    *,
    state_log_path: str,
    command_file_path: str,
    tick_interval: float,
    max_runtime: Optional[float],
    max_actions: Optional[int],
    rng: Optional[random.Random] = None,
    trajectory_path: Optional[str] = None,
    sleeper=time.sleep,
    clock=time.monotonic,
) -> int:
    rng = rng or random.Random()
    reader = JsonlStateReader(state_log_path)
    last_identity: Optional[tuple[Any, ...]] = None
    last_change = clock()
    last_written: Optional[str] = None
    actions_issued = 0
    started = clock()
    stale_announced = False
    os.makedirs(os.path.dirname(os.path.abspath(command_file_path)) or ".", exist_ok=True)

    run_id = os.environ.get("GAME_TEST_RUN_ID", "run_01")
    traj_path = trajectory_path or os.environ.get("GAME_TEST_TRAJECTORY_PATH", f"trajectory_{run_id}_random.jsonl")
    traj_logger = TrajectoryLogger(traj_path) if TrajectoryLogger else None
    visits_grid: dict[tuple[int, int], int] = {}
    cell_size = 0.5
    last_state: Optional[dict[str, Any]] = None

    print(f"[random] state_log={state_log_path}")
    print(f"[random] command_file={command_file_path}")

    try:
        while not _shutdown:
            now = clock()
            if max_runtime is not None and (now - started) >= max_runtime:
                print(f"[random] max runtime ({max_runtime:.1f}s) reached")
                break
            if max_actions is not None and actions_issued >= max_actions:
                break
            state = reader.read_last_state()
            if state is None:
                sleeper(tick_interval)
                continue
            last_state = state
            px = float(state.get("playerX", 0.0))
            py = float(state.get("playerY", 0.0))
            cx = int(math.floor(px / cell_size))
            cy = int(math.floor(py / cell_size))
            identity = telemetry_identity(state)
            if last_identity is None or identity != last_identity:
                last_identity = identity
                last_change = now
                stale_announced = False
                visits_grid[(cx, cy)] = visits_grid.get((cx, cy), 0) + 1
            elif (now - last_change) > STALE_TELEMETRY_TIMEOUT_SEC:
                if not stale_announced:
                    print("[random] telemetry is stale; writing STOP")
                    stale_announced = True
                if last_written != "STOP":
                    last_written = write_command(command_file_path, "STOP")
                sleeper(tick_interval)
                continue
            action = rng.choice(SUPPORTED_COMMANDS)
            last_written = write_command(command_file_path, action)
            _write_visit_grid(visits_grid, cell_size)
            _append_live_telemetry(state, action, actions_issued + 1)
            if traj_logger:
                traj_logger.log_tick(
                    seq=int(state.get("seq", actions_issued)),
                    tick=actions_issued,
                    game_time=float(state.get("gameTime", state.get("timestamp", actions_issued * tick_interval))),
                    command=action,
                    pos_before=(px, py),
                    cell_before=(cx, cy),
                )
            actions_issued += 1
            print(
                f"[random] seq={state.get('seq')} pos=({px:.2f},"
                f"{py:.2f}) cmd={action}"
            )
            sys.stdout.flush()
            sleeper(tick_interval)
    finally:
        if traj_logger:
            traj_logger.flush()
        write_stop_if_possible(command_file_path)
        if last_state is not None:
            try:
                _append_live_telemetry(last_state, "STOP", actions_issued + 1)
            except Exception:
                pass
        _write_visit_grid(visits_grid, cell_size)
        print("[random] shutdown; STOP written")
    return 0


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Random baseline Unity 2D test agent")
    parser.add_argument("--state-log", default=YOUR_STATE_LOG_PATH)
    parser.add_argument("--command-file", default=YOUR_COMMAND_FILE_PATH)
    parser.add_argument("--tick", type=float, default=TICK_INTERVAL_SEC)
    parser.add_argument("--max-runtime", type=float, default=DEFAULT_MAX_RUNTIME_SEC)
    parser.add_argument("--max-actions", type=int, default=None)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--trajectory-path", default=None)
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)
    if hasattr(signal, "SIGINT"):
        signal.signal(signal.SIGINT, _request_shutdown)
    rng = random.Random(args.seed)
    return run_loop(
        state_log_path=args.state_log,
        command_file_path=args.command_file,
        tick_interval=args.tick,
        max_runtime=args.max_runtime,
        max_actions=args.max_actions,
        rng=rng,
        trajectory_path=args.trajectory_path,
    )


if __name__ == "__main__":
    sys.exit(main())
