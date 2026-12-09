#!/usr/bin/env python3
"""Heuristic exploration agent entry point.

Reads Unity JSONL telemetry, scores MOVE_*/STOP with a visit heatmap, and
writes ai_command.txt. Standard library only.

Environment overrides:
  GAME_TEST_BRIDGE_DIR   shared folder containing the command and log files
  GAME_TEST_STATE_LOG    full path to game_state_log.jsonl
  GAME_TEST_COMMAND_FILE full path to ai_command.txt
"""

from __future__ import annotations


import argparse
import os
import signal
import sys
import time
from typing import Any, Optional

import paths
from command_bridge import SUPPORTED_COMMANDS, write_command, write_stop_if_possible
from jsonl_reader import JsonlStateReader, telemetry_identity
from utility_agent import UtilityAgent, format_scores

# ---------------------------------------------------------------------------
# Configuration
# Paths default to <repo>/bridge and can be overridden by environment variables
# or CLI flags. They are not machine-specific absolute paths.
# ---------------------------------------------------------------------------
YOUR_STATE_LOG_PATH = os.environ.get("GAME_TEST_STATE_LOG", paths.state_log_path())
YOUR_COMMAND_FILE_PATH = os.environ.get("GAME_TEST_COMMAND_FILE", paths.command_file_path())

TICK_INTERVAL_SEC = 0.25
UTILITY_WEIGHTS = {"w1": 1.0, "w2": 1.2, "w3": 0.35}
HEATMAP_CELL_SIZE = 0.5
STALE_TELEMETRY_TIMEOUT_SEC = 3.0
MAX_RUNTIME_SEC: Optional[float] = None
MAX_ACTIONS: Optional[int] = None
COMMAND_HEARTBEAT_SEC = 2.0
VERBOSE = True

_shutdown = False
_stale_announced = False


def _request_shutdown(_signum: int, _frame: Any) -> None:
    global _shutdown
    _shutdown = True


def run_loop(
    *,
    state_log_path: str,
    command_file_path: str,
    tick_interval: float,
    max_runtime: Optional[float],
    max_actions: Optional[int],
    agent: Optional[UtilityAgent] = None,
    sleeper=time.sleep,
    clock=time.monotonic,
) -> int:
    global _stale_announced
    agent = agent or UtilityAgent(
        weights=UTILITY_WEIGHTS,
        cell_size=HEATMAP_CELL_SIZE,
    )
    reader = JsonlStateReader(state_log_path)
    last_identity: Optional[tuple[Any, ...]] = None
    last_change = clock()
    last_written: Optional[str] = None
    last_write_time = 0.0
    actions_issued = 0
    started = clock()
    os.makedirs(os.path.dirname(os.path.abspath(command_file_path)) or ".", exist_ok=True)

    if VERBOSE:
        print(f"[utility] state_log={state_log_path}")
        print(f"[utility] command_file={command_file_path}")
        print(f"[utility] commands={','.join(SUPPORTED_COMMANDS)}")

    while not _shutdown:
        now = clock()
        if max_runtime is not None and (now - started) >= max_runtime:
            print("[utility] max runtime reached")
            break
        if max_actions is not None and actions_issued >= max_actions:
            print("[utility] max actions reached")
            break

        state = reader.read_last_state()
        if state is None:
            if VERBOSE and not _stale_announced:
                print("[utility] waiting for a valid telemetry object; not issuing a command")
                _stale_announced = True
            sleeper(tick_interval)
            continue

        identity = telemetry_identity(state)
        if last_identity is None or identity != last_identity:
            agent.observe(state)
            last_identity = identity
            last_change = now
            stream_fresh = True
        else:
            stream_fresh = (now - last_change) <= STALE_TELEMETRY_TIMEOUT_SEC

        if not stream_fresh:
            if not _stale_announced:
                print("[utility] telemetry is stale; writing STOP and pausing movement")
                _stale_announced = True
            if last_written != "STOP":
                last_written = write_command(command_file_path, "STOP")
                last_write_time = now
            sleeper(tick_interval)
            continue

        if _stale_announced:
            print("[utility] telemetry resumed")
            _stale_announced = False

        action, scores = agent.select_action(state)
        heartbeat_due = (now - last_write_time) >= COMMAND_HEARTBEAT_SEC
        if action != last_written or heartbeat_due:
            last_written = write_command(command_file_path, action)
            last_write_time = now
            actions_issued += 1
            if VERBOSE:
                print(
                    f"[utility] seq={state.get('seq')} pos=({state['playerX']:.2f},"
                    f"{state['playerY']:.2f}) cmd={action} {format_scores(scores)}"
                )
        sys.stdout.flush()
        sleeper(tick_interval)

    write_stop_if_possible(command_file_path)
    print("[utility] shutdown; STOP written")
    return 0


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Heuristic Unity 2D test agent")
    parser.add_argument("--state-log", default=YOUR_STATE_LOG_PATH)
    parser.add_argument("--command-file", default=YOUR_COMMAND_FILE_PATH)
    parser.add_argument("--tick", type=float, default=TICK_INTERVAL_SEC)
    parser.add_argument("--max-runtime", type=float, default=MAX_RUNTIME_SEC)
    parser.add_argument("--max-actions", type=int, default=MAX_ACTIONS)
    parser.add_argument("--trajectory-path", default=None)
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    global VERBOSE
    args = parse_args(argv)
    VERBOSE = not args.quiet
    from utility_agent import run_agent
    run_agent(
        state_log=args.state_log,
        command_file=args.command_file,
        tick_interval=args.tick,
        max_runtime=args.max_runtime,
        max_actions=args.max_actions,
        trajectory_path=args.trajectory_path,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
