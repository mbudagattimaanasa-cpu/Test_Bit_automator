#!/usr/bin/env python3
"""Offline telemetry simulator for testing the bridge, agents, and dashboard.

NOTE: This is a testing fixture and dry-run tool only. It does not replace
live Unity Play-mode testing.
"""

from __future__ import annotations

import json
import os
import sys
import time

_DIR = os.path.dirname(os.path.abspath(__file__))
if _DIR not in sys.path:
    sys.path.insert(0, _DIR)

import command_bridge
import paths


def run_simulation(duration_sec: float = 30.0, tick_interval: float = 0.25):
    print("=================================================================")
    print(" Offline Unity Telemetry Simulator")
    print(" (Simulates Level_01 physics & AICommandBridge responses)")
    print("=================================================================")
    
    bridge_dir = paths.bridge_dir()
    cmd_file = paths.command_file_path()
    state_log = paths.state_log_path()
    anom_log = paths.anomaly_log_path()
    ev_dir = paths.evidence_dir()

    os.makedirs(bridge_dir, exist_ok=True)
    os.makedirs(ev_dir, exist_ok=True)

    # Initialize bridge files
    with open(state_log, "w", encoding="utf-8") as f:
        f.write("")
    if not os.path.isfile(cmd_file):
        with open(cmd_file, "w", encoding="utf-8") as f:
            f.write("STOP\n")

    # Virtual state in Level_01
    player_x = 0.0
    player_y = 0.0
    key_x, key_y = 3.5, 0.0
    b1_x, b1_y = 0.0, 3.5
    b2_x, b2_y = -3.5, 0.0
    exit_x, exit_y = 0.0, -3.5

    has_key = False
    b1_pressed = False
    b2_pressed = False
    exit_unlocked = False

    seq = 0
    start_time = time.time()
    speed = 4.0 # units per second

    print(f"[sim] Streaming telemetry to {state_log} for {duration_sec}s...")
    print(f"[sim] Polling AI commands from {cmd_file}...")

    try:
        while time.time() - start_time < duration_sec:
            # Read last command from bridge
            cmd = "STOP"
            if os.path.isfile(cmd_file):
                try:
                    with open(cmd_file, "r", encoding="utf-8") as f:
                        cmd = f.read().strip()
                except OSError:
                    pass

            # Update virtual physics based on command
            dx, dy = 0.0, 0.0
            if cmd == "MOVE_UP": dy = 1.0
            elif cmd == "MOVE_DOWN": dy = -1.0
            elif cmd == "MOVE_LEFT": dx = -1.0
            elif cmd == "MOVE_RIGHT": dx = 1.0

            player_x += dx * speed * tick_interval
            player_y += dy * speed * tick_interval

            # Check simulated collisions
            if not has_key and abs(player_x - key_x) < 0.5 and abs(player_y - key_y) < 0.5:
                has_key = True
                print(f"[sim] >>> KEY COLLECTED at ({player_x:.1f}, {player_y:.1f})")

            if not b1_pressed and abs(player_x - b1_x) < 0.5 and abs(player_y - b1_y) < 0.5:
                b1_pressed = True
                print(f"[sim] >>> BUTTON 1 PRESSED at ({player_x:.1f}, {player_y:.1f})")

            if not b2_pressed and abs(player_x - b2_x) < 0.5 and abs(player_y - b2_y) < 0.5:
                b2_pressed = True
                print(f"[sim] >>> BUTTON 2 PRESSED at ({player_x:.1f}, {player_y:.1f})")

            if has_key and b1_pressed and b2_pressed and not exit_unlocked:
                exit_unlocked = True
                print(f"[sim] >>> ALL OBJECTIVES COMPLETE! EXIT UNLOCKED!")

            seq += 1
            now = time.time()
            snapshot = {
                "seq": seq,
                "timestamp": now - start_time,
                "gameTime": now - start_time,
                "playerX": player_x,
                "playerY": player_y,
                "velocityX": dx * speed,
                "velocityY": dy * speed,
                "hasKey": has_key,
                "button1Pressed": b1_pressed,
                "button2Pressed": b2_pressed,
                "exitUnlocked": exit_unlocked,
                "aiControlEnabled": True,
                "command": cmd,
                "hudShowsKeyCollected": has_key,
                "keyPresent": not has_key,
                "keyX": key_x,
                "keyY": key_y,
                "button1X": b1_x,
                "button1Y": b1_y,
                "button2X": b2_x,
                "button2Y": b2_y,
                "exitX": exit_x,
                "exitY": exit_y
            }

            # Append to log
            with open(state_log, "a", encoding="utf-8") as f:
                f.write(json.dumps(snapshot) + "\n")

            time.sleep(tick_interval)

    except KeyboardInterrupt:
        print("\n[sim] Simulation interrupted.")

    print(f"[sim] Simulation finished. Total telemetry records: {seq}")


if __name__ == "__main__":
    dur = float(sys.argv[1]) if len(sys.argv) > 1 else 30.0
    run_simulation(duration_sec=dur)

