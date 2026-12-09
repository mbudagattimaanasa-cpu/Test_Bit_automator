import json
import os
import sys
import threading
import time
import urllib.request
from http.server import HTTPServer
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir)))

import local_bridge


def test_list_anomaly_files_filters_non_anomalies_and_sorts_newest_first(tmp_path) -> None:
    # Non-anomaly JSON files that must be ignored
    for ignored_name in (
        "weights.json",
        "heatmap_latest.json",
        "live_telemetry.json",
        "level_data.json",
        "map_bounds.json",
        "action_trace.json",
    ):
        (tmp_path / ignored_name).write_text(json.dumps({"ok": True}), encoding="utf-8")

    # Corrupt JSON and unrelated JSON must also be ignored
    (tmp_path / "corrupt.json").write_text("{bad json", encoding="utf-8")
    (tmp_path / "other.json").write_text(json.dumps({"foo": "bar"}), encoding="utf-8")

    older = tmp_path / "ANOM-run_01-1-KEY_STATE_FAILURE.json"
    newer = tmp_path / "ANOM-run_02-1-BOUNDARY_VIOLATION.json"
    older.write_text(
        json.dumps({"anomalyId": "ANOM-run_01-1-KEY_STATE_FAILURE", "ruleId": "KEY_STATE_FAILURE"}),
        encoding="utf-8",
    )
    newer.write_text(
        json.dumps({"anomalyId": "ANOM-run_02-1-BOUNDARY_VIOLATION", "ruleId": "BOUNDARY_VIOLATION"}),
        encoding="utf-8",
    )

    now = time.time()
    os.utime(older, (now - 10, now - 10))
    os.utime(newer, (now, now))

    result = local_bridge.list_anomaly_files(str(tmp_path))
    assert result == [
        {"file": "ANOM-run_02-1-BOUNDARY_VIOLATION.json", "id": "ANOM-run_02-1-BOUNDARY_VIOLATION"},
        {"file": "ANOM-run_01-1-KEY_STATE_FAILURE.json", "id": "ANOM-run_01-1-KEY_STATE_FAILURE"},
    ]


def test_post_run_truncates_live_telemetry_and_resets_heatmap_before_launch(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("GAME_TEST_EVIDENCE_DIR", str(tmp_path))
    telemetry_file = tmp_path / "live_telemetry.json"
    telemetry_file.write_text('{"seq": 1, "playerX": 0.0, "playerY": 0.0}\n', encoding="utf-8")
    heatmap_file = tmp_path / "heatmap_latest.json"
    heatmap_file.write_text(
        json.dumps({"cell_size": 0.5, "total_cells": 1, "cells": [{"cell_x": 0, "cell_y": 0, "world_x": 0.25, "world_y": 0.25, "visits": 4}]}),
        encoding="utf-8",
    )

    mock_proc = MagicMock()
    mock_proc.pid = 43210
    mock_proc.poll.return_value = 0

    srv = HTTPServer(("127.0.0.1", 0), local_bridge.BridgeRequestHandler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        with patch("local_bridge.subprocess.Popen", return_value=mock_proc) as popen_mock:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/run",
                data=json.dumps({"script": "run_utility_agent.py"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req) as resp:
                assert resp.status == 200
                body = json.loads(resp.read().decode("utf-8"))
                assert body["status"] == "ok"
                assert body["pid"] == 43210
            popen_mock.assert_called_once()
        assert telemetry_file.read_text(encoding="utf-8") == ""
        assert json.loads(heatmap_file.read_text(encoding="utf-8")) == {
            "cell_size": 0.5,
            "total_cells": 0,
            "cells": [],
        }
        assert not (tmp_path / "heatmap_latest.json.tmp").exists()
    finally:
        local_bridge._current_proc = None
        srv.shutdown()
        srv.server_close()


def test_handle_run_does_not_pipe_stdout_or_cap_live_runs(tmp_path, monkeypatch):
    import run_utility_agent

    assert run_utility_agent.MAX_ACTIONS is None
    assert run_utility_agent.MAX_RUNTIME_SEC is None

    monkeypatch.setenv("GAME_TEST_EVIDENCE_DIR", str(tmp_path))
    monkeypatch.setattr(local_bridge, "_current_proc", None)

    script_dir = os.path.dirname(os.path.abspath(local_bridge.__file__))
    dummy_name = "_tmp_pipe_test_child.py"
    dummy_path = os.path.join(script_dir, dummy_name)
    marker = tmp_path / "done.txt"
    with open(dummy_path, "w", encoding="utf-8") as f:
        f.write(
            "import sys\n"
            "for i in range(400):\n"
            "    print(f'[AGENT] Player movement verified: pos=({i}.00, 0.00) cmd=MOVE_RIGHT')\n"
            "sys.stdout.flush()\n"
            f"open({str(marker)!r}, 'w', encoding='utf-8').write('ok')\n"
        )

    srv = HTTPServer(("127.0.0.1", 0), local_bridge.BridgeRequestHandler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/run",
            data=json.dumps({"script": dummy_name}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req) as resp:
            assert resp.status == 200
        proc = local_bridge._current_proc
        assert proc is not None
        assert proc.wait(timeout=5) == 0
        assert marker.read_text(encoding="utf-8") == "ok"
    finally:
        if os.path.exists(dummy_path):
            os.remove(dummy_path)
        local_bridge._current_proc = None
        srv.shutdown()
        srv.server_close()
