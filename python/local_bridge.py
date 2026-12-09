#!/usr/bin/env python3
"""Local Execution Bridge for Dashboard Controls.

Runs an HTTP server on port 5050 with CORS enabled.
Endpoints:
  GET  /anomalies - Lists valid anomaly JSON files in evidence/ (newest-first)
  GET  /heatmap   - Returns current evidence/heatmap_latest.json
  GET  /telemetry - Returns current evidence/live_telemetry.json (JSONL text)
  GET  /evidence/<file> - Returns a JSON or PNG file from evidence/
  GET  /reports/<file>  - Returns a Markdown report from reports/
  GET  /bridge/<file>   - Returns a JSONL file from bridge/
  POST /run       - Launches agent scripts asynchronously via subprocess.Popen
  POST /wasd      - Writes manual WASD navigation commands to Unity's ai_command.txt
  POST /stop      - Stops active agents and writes STOP command
  POST /weights   - Atomically updates utility agent weights in evidence/weights.json
"""

from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import HTTPServer, BaseHTTPRequestHandler
from typing import Optional
from urllib.parse import urlparse

import paths
import anomaly_processor
import command_bridge
from jsonl_reader import JsonlStateReader, telemetry_identity

PORT = 5050
_current_proc: Optional[subprocess.Popen] = None
_manual_sync_stop = threading.Event()
_manual_sync_thread: Optional[threading.Thread] = None
_last_bug_reports_mtime: Optional[float] = None
NON_ANOMALY_JSON_FILES = frozenset({
    "heatmap_latest.json",
    "live_telemetry.json",
    "weights.json",
    "level_data.json",
    "level_data_python.json",
    "map_bounds.json",
    "action_trace.json",
})


def list_anomaly_files(evidence_dir: Optional[str] = None) -> list[dict[str, str]]:
    """List valid anomaly JSON files in evidence_dir sorted newest-first."""
    target_dir = evidence_dir if evidence_dir is not None else paths.evidence_dir()
    if not os.path.isdir(target_dir):
        return []

    found: list[tuple[float, str, str]] = []
    for name in os.listdir(target_dir):
        if not name.lower().endswith(".json") or name.lower() in NON_ANOMALY_JSON_FILES:
            continue
        full_path = os.path.join(target_dir, name)
        if not os.path.isfile(full_path):
            continue
        try:
            with open(full_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict) or ("anomalyId" not in data and "ruleId" not in data):
                continue
            anomaly_id = str(data.get("anomalyId") or os.path.splitext(name)[0])
            mtime = os.path.getmtime(full_path)
            found.append((mtime, name, anomaly_id))
        except Exception:
            continue

    found.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [{"file": name, "id": anomaly_id} for _, name, anomaly_id in found]


def reset_live_telemetry(telemetry_path: Optional[str] = None) -> str:
    """Truncate live_telemetry.json so a new run starts with an empty stream."""
    target = telemetry_path if telemetry_path is not None else paths.live_telemetry_file_path()
    os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
    with open(target, "w", encoding="utf-8"):
        pass
    return target


def _record_wasd_telemetry_and_heatmap(cmd: str) -> None:
    """Append live_telemetry.json and update heatmap_latest.json from latest game_state.jsonl."""
    try:
        state = JsonlStateReader(paths.state_log_path()).read_last_state()
        if not isinstance(state, dict):
            return

        px = float(state.get("playerX", 0.0))
        py = float(state.get("playerY", 0.0))
        game_time = float(state.get("gameTime", state.get("timestamp", 0.0)))

        tel_path = paths.live_telemetry_file_path()
        os.makedirs(os.path.dirname(os.path.abspath(tel_path)), exist_ok=True)
        seq = state.get("seq")
        if seq is None:
            existing_lines = 0
            if os.path.isfile(tel_path):
                with open(tel_path, "r", encoding="utf-8") as f:
                    existing_lines = sum(1 for ln in f if ln.strip())
            seq = existing_lines + 1
        entry = {
            "seq": seq,
            "command": cmd,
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
        with open(tel_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")

        cell_size = 0.5
        cx = math.floor(px / cell_size)
        cy = math.floor(py / cell_size)
        hm_path = paths.heatmap_file_path()
        os.makedirs(os.path.dirname(os.path.abspath(hm_path)), exist_ok=True)
        visits_map: dict[tuple[int, int], int] = {}
        if os.path.isfile(hm_path):
            try:
                with open(hm_path, "r", encoding="utf-8") as f:
                    existing_hm = json.load(f)
                for cell in existing_hm.get("cells", []):
                    visits_map[(int(cell["cell_x"]), int(cell["cell_y"]))] = int(cell.get("visits", 0))
            except Exception:
                visits_map = {}
        visits_map[(cx, cy)] = visits_map.get((cx, cy), 0) + 1
        hm_payload = {
            "cell_size": cell_size,
            "total_cells": len(visits_map),
            "cells": [
                {
                    "cell_x": int(kx),
                    "cell_y": int(ky),
                    "world_x": round(kx * cell_size + cell_size / 2.0, 3),
                    "world_y": round(ky * cell_size + cell_size / 2.0, 3),
                    "visits": int(cnt),
                }
                for (kx, ky), cnt in visits_map.items()
            ],
        }
        tmp_hm = hm_path + ".tmp"
        with open(tmp_hm, "w", encoding="utf-8") as f:
            json.dump(hm_payload, f, indent=2)
        os.replace(tmp_hm, hm_path)
    except Exception:
        pass


def _stop_manual_telemetry_sync() -> None:
    """Stop any active Human Playtest background telemetry sync thread."""
    global _manual_sync_thread
    _manual_sync_stop.set()
    if _manual_sync_thread is not None and _manual_sync_thread.is_alive():
        _manual_sync_thread.join(timeout=0.5)
    _manual_sync_thread = None


def _start_manual_telemetry_sync() -> None:
    """Start a daemon thread syncing Unity's game_state.jsonl into live_telemetry & heatmap."""
    global _manual_sync_thread
    _stop_manual_telemetry_sync()
    _manual_sync_stop.clear()

    def _sync_loop() -> None:
        last_key = None
        while not _manual_sync_stop.is_set():
            try:
                state = JsonlStateReader(paths.state_log_path()).read_last_state()
                if isinstance(state, dict):
                    px = round(float(state.get("playerX", 0.0)), 3)
                    py = round(float(state.get("playerY", 0.0)), 3)
                    key = (telemetry_identity(state), px, py)
                    if last_key is None or key != last_key:
                        last_key = key
                        _record_wasd_telemetry_and_heatmap("MANUAL")
            except Exception:
                pass
            _manual_sync_stop.wait(0.15)

    _manual_sync_thread = threading.Thread(target=_sync_loop, daemon=True)
    _manual_sync_thread.start()


def _sync_live_bug_reports(force: bool = False) -> None:
    """Normalize bridge/bug_reports.jsonl into evidence/ANOM-live-*.json when updated."""
    global _last_bug_reports_mtime
    try:
        bug_reports_path = anomaly_processor.default_bug_reports_path()
        if not os.path.isfile(bug_reports_path):
            return
        mtime = os.path.getmtime(bug_reports_path)
        if not force and _last_bug_reports_mtime is not None and mtime == _last_bug_reports_mtime:
            return
        live_records = anomaly_processor.load_bug_reports(bug_reports_path)
        _last_bug_reports_mtime = mtime
        if live_records:
            anomaly_processor.write_live_evidence_files(paths.evidence_dir(), live_records)
    except Exception:
        pass


def reset_heatmap_file(heatmap_path: Optional[str] = None) -> str:
    """Atomically reset heatmap_latest.json to an empty grid before a new run."""
    target = heatmap_path if heatmap_path is not None else paths.heatmap_file_path()
    os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
    tmp_path = target + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump({"cell_size": 0.5, "total_cells": 0, "cells": []}, f, indent=2)
    os.replace(tmp_path, target)
    return target


class BridgeRequestHandler(BaseHTTPRequestHandler):
    def _send_cors_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")

    def do_OPTIONS(self):
        self.send_response(200)
        self._send_cors_headers()
        self.end_headers()

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/anomalies":
            _sync_live_bug_reports(force=False)
            anomalies = list_anomaly_files()
            self._send_json(200, {"status": "ok", "anomalies": anomalies})
        elif path == "/heatmap":
            heatmap_path = paths.heatmap_file_path()
            data = {"cell_size": 0.5, "total_cells": 0, "cells": []}
            if os.path.isfile(heatmap_path):
                try:
                    with open(heatmap_path, "r", encoding="utf-8") as f:
                        loaded = json.load(f)
                    if isinstance(loaded, dict) and isinstance(loaded.get("cells"), list):
                        data = loaded
                except Exception:
                    pass
            self._send_json(200, data)
        elif path == "/telemetry":
            telemetry_path = paths.live_telemetry_file_path()
            text = ""
            if os.path.isfile(telemetry_path):
                try:
                    with open(telemetry_path, "r", encoding="utf-8") as f:
                        text = f.read()
                except Exception:
                    text = ""
            self._send_text(200, text)
        elif path.startswith("/evidence/"):
            filename = os.path.basename(path[len("/evidence/"):])
            if not (filename.endswith(".json") or filename.endswith(".png")):
                self._send_json(400, {"status": "error", "message": "Invalid evidence file"})
                return
            target = os.path.join(paths.evidence_dir(), filename)
            if not os.path.isfile(target):
                self._send_json(404, {"status": "error", "message": "Not Found"})
                return
            try:
                if filename.endswith(".png"):
                    with open(target, "rb") as f:
                        raw = f.read()
                    self._send_bytes(200, raw, content_type="image/png")
                else:
                    with open(target, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    self._send_json(200, data)
            except Exception as ex:
                self._send_json(500, {"status": "error", "message": str(ex)})
        elif path.startswith("/reports/"):
            filename = os.path.basename(path[len("/reports/"):])
            if not filename.endswith(".md"):
                self._send_json(400, {"status": "error", "message": "Invalid report file"})
                return
            target = os.path.join(paths.reports_dir(), filename)
            if not os.path.isfile(target):
                self._send_json(404, {"status": "error", "message": "Report file not found", "file": filename})
                return
            try:
                with open(target, "r", encoding="utf-8") as f:
                    text = f.read()
                self._send_text(200, text, content_type="text/markdown; charset=utf-8")
            except Exception as ex:
                self._send_json(500, {"status": "error", "message": str(ex)})
        elif path.startswith("/bridge/"):
            filename = os.path.basename(path[len("/bridge/"):])
            if not filename.endswith(".jsonl"):
                self._send_json(400, {"status": "error", "message": "Invalid bridge file"})
                return
            target = os.path.join(paths.bridge_dir(), filename)
            if not os.path.isfile(target):
                self._send_json(404, {"status": "error", "message": "Bridge file not found", "file": filename})
                return
            try:
                with open(target, "r", encoding="utf-8") as f:
                    text = f.read()
                self._send_text(200, text)
            except Exception as ex:
                self._send_json(500, {"status": "error", "message": str(ex)})
        else:
            self._send_json(404, {"status": "error", "message": "Not Found"})

    def do_POST(self):
        content_length = int(self.headers.get("Content-Length", 0))
        post_data = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"

        try:
            payload = json.loads(post_data) if post_data.strip() else {}
        except json.JSONDecodeError:
            self._send_json(400, {"status": "error", "message": "Invalid JSON"})
            return

        if self.path == "/run":
            self.handle_run(payload)
        elif self.path == "/wasd":
            self.handle_wasd(payload)
        elif self.path == "/stop":
            self.handle_stop()
        elif self.path == "/weights":
            self.handle_weights(payload)
        else:
            self._send_json(404, {"status": "error", "message": "Not Found"})

    def handle_run(self, payload: dict):
        global _current_proc
        _stop_manual_telemetry_sync()
        script_name = payload.get("script")
        if not script_name:
            self._send_json(400, {"status": "error", "message": "Missing 'script' parameter"})
            return

        SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
        script_path = os.path.join(SCRIPT_DIR, script_name)

        if not os.path.exists(script_path):
            error_msg = f"Script not found: {script_path}"
            print(f"[BRIDGE ERROR] {error_msg}")
            self._send_json(404, {"status": "error", "message": error_msg})
            return

        # Terminate existing background process if still running
        if _current_proc is not None and _current_proc.poll() is None:
            try:
                _current_proc.terminate()
            except Exception as e:
                print(f"[BRIDGE WARNING] Failed to terminate previous process: {e}")

        try:
            reset_live_telemetry()
            reset_heatmap_file()
            _current_proc = subprocess.Popen(
                [sys.executable, script_path],
                cwd=SCRIPT_DIR,
            )
            print(f"[BRIDGE] Started {script_name} with PID {_current_proc.pid} in {SCRIPT_DIR}")
            self._send_json(200, {
                "status": "ok",
                "message": f"Executing {script_name}",
                "pid": _current_proc.pid
            })
        except Exception as ex:
            print(f"[BRIDGE ERROR] Execution failed for {script_path}: {ex}")
            self._send_json(500, {"status": "error", "message": str(ex)})

    def handle_wasd(self, payload: dict):
        cmd = payload.get("command") or payload.get("cmd")
        if not cmd:
            self._send_json(400, {"status": "error", "message": "Missing 'command' parameter"})
            return

        cmd = str(cmd).strip().upper()
        cmd_file = paths.command_file_path()

        if cmd == "MANUAL":
            try:
                directory = os.path.dirname(os.path.abspath(cmd_file)) or "."
                os.makedirs(directory, exist_ok=True)
                fd, tmp_path = tempfile.mkstemp(prefix=".ai_command_", suffix=".tmp", dir=directory)
                try:
                    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                        handle.write("MANUAL\n")
                        handle.flush()
                        os.fsync(handle.fileno())
                    last_err: OSError | None = None
                    for attempt in range(10):
                        try:
                            os.replace(tmp_path, cmd_file)
                            last_err = None
                            break
                        except (PermissionError, OSError) as exc:
                            last_err = exc
                            time.sleep(0.01 * (attempt + 1))
                    if last_err is not None:
                        raise last_err
                finally:
                    if os.path.exists(tmp_path):
                        try:
                            os.remove(tmp_path)
                        except OSError:
                            pass
                _stop_manual_telemetry_sync()
                reset_live_telemetry()
                reset_heatmap_file()
                _start_manual_telemetry_sync()
                print(f"[BRIDGE] WASD Command written to {cmd_file}: MANUAL")
                self._send_json(200, {"status": "ok", "command": "MANUAL", "file": cmd_file})
            except Exception as ex:
                self._send_json(500, {"status": "error", "message": str(ex)})
            return

        try:
            command_bridge.write_command(cmd_file, cmd)
            _record_wasd_telemetry_and_heatmap(cmd)
            print(f"[BRIDGE] WASD Command written to {cmd_file}: {cmd}")
            self._send_json(200, {
                "status": "ok",
                "command": cmd,
                "file": cmd_file
            })
        except ValueError as ex:
            self._send_json(400, {"status": "error", "message": str(ex)})
        except Exception as ex:
            self._send_json(500, {"status": "error", "message": str(ex)})

    def handle_stop(self):
        global _current_proc
        _stop_manual_telemetry_sync()
        if _current_proc is not None and _current_proc.poll() is None:
            try:
                _current_proc.terminate()
            except Exception:
                pass
            _current_proc = None

        try:
            command_bridge.write_stop_if_possible(paths.command_file_path())
            _sync_live_bug_reports(force=True)
            self._send_json(200, {"status": "ok", "message": "Agent stopped"})
        except Exception as ex:
            self._send_json(500, {"status": "error", "message": str(ex)})

    def handle_weights(self, payload: dict):
        if not isinstance(payload, dict):
            self._send_json(400, {"status": "error", "message": "Payload must be a JSON object"})
            return

        required_keys = ("w1_Novelty", "w2_Proximity", "w3_VisitPenalty")
        weights = {}
        for key in required_keys:
            if key not in payload or payload[key] is None or isinstance(payload[key], bool):
                self._send_json(400, {"status": "error", "message": f"Missing or invalid '{key}' parameter"})
                return
            try:
                val = float(payload[key])
            except (TypeError, ValueError):
                self._send_json(400, {"status": "error", "message": f"Invalid float value for '{key}'"})
                return
            if not math.isfinite(val):
                self._send_json(400, {"status": "error", "message": f"Non-finite float value for '{key}'"})
                return
            weights[key] = val

        weights_path = paths.weights_file_path()
        evidence_dir = os.path.dirname(weights_path)
        tmp_path = os.path.join(evidence_dir, "weights.json.tmp")

        try:
            os.makedirs(evidence_dir, exist_ok=True)
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(weights, f, indent=2)
            os.replace(tmp_path, weights_path)
            print(f"[BRIDGE] Weights updated: {weights}", flush=True)
            self._send_json(200, {"status": "ok", "weights": weights})
        except Exception as ex:
            print(f"[BRIDGE ERROR] Failed to update weights: {ex}", flush=True)
            self._send_json(500, {"status": "error", "message": str(ex)})

    def _send_json(self, code: int, data: dict):
        response_bytes = json.dumps(data).encode("utf-8")
        self.send_response(code)
        self._send_cors_headers()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(response_bytes)))
        self.end_headers()
        self.wfile.write(response_bytes)

    def _send_text(self, code: int, text: str, content_type: str = "text/plain; charset=utf-8"):
        self._send_bytes(code, text.encode("utf-8"), content_type=content_type)

    def _send_bytes(self, code: int, response_bytes: bytes, content_type: str = "application/octet-stream"):
        self.send_response(code)
        self._send_cors_headers()
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(response_bytes)))
        self.end_headers()
        self.wfile.write(response_bytes)

    def log_message(self, format, *args):
        sys.stdout.write(f"[HTTP] {self.address_string()} - {format % args}\n")
        sys.stdout.flush()


def run_server(port: int = PORT):
    HTTPServer.allow_reuse_address = True
    server = HTTPServer(("0.0.0.0", port), BridgeRequestHandler)
    print("===========================================================")
    print(f" Local Python Execution Bridge running on port {port}")
    print(" Listening for /run and /wasd requests from Dashboard")
    print("===========================================================")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[BRIDGE] Server shutting down.")
        server.server_close()


if __name__ == "__main__":
    run_server()
