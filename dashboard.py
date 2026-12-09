#!/usr/bin/env python3
"""Lightweight, zero-dependency live demonstration dashboard for game testing.

Runs a local web server (http://127.0.0.1:8050) providing real-time telemetry,
interactive 2D minimap with player trajectory, watchdog anomaly cards,
and Markdown QA report viewing.
"""

from __future__ import annotations

import http.server
import json
import os
import socketserver
import sys
import time
import urllib.parse
from typing import Any, Optional

_DIR = os.path.dirname(os.path.abspath(__file__))
_PYTHON_DIR = os.path.join(_DIR, "python")
if _PYTHON_DIR not in sys.path:
    sys.path.insert(0, _PYTHON_DIR)

import paths
import jsonl_reader
import anomaly_processor


PORT = int(os.environ.get("GAME_DASHBOARD_PORT", "8050"))

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>2D Game Testing Agent - Live QA Dashboard</title>
  <style>
    :root {
      --bg: #0f172a;
      --card-bg: #1e293b;
      --border: #334155;
      --text: #f8fafc;
      --text-muted: #94a3b8;
      --accent: #38bdf8;
      --accent-hover: #0284c7;
      --success: #22c55e;
      --warning: #f59e0b;
      --danger: #ef4444;
      --font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      background: var(--bg);
      color: var(--text);
      font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      line-height: 1.5;
      padding: 1.5rem;
    }
    header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding-bottom: 1rem;
      border-bottom: 1px solid var(--border);
      margin-bottom: 1.5rem;
    }
    h1 { font-size: 1.5rem; font-weight: 700; color: var(--accent); }
    .badge {
      display: inline-flex;
      align-items: center;
      gap: 0.4rem;
      padding: 0.25rem 0.75rem;
      border-radius: 9999px;
      font-size: 0.85rem;
      font-weight: 600;
      background: var(--card-bg);
      border: 1px solid var(--border);
    }
    .status-dot { width: 8px; height: 8px; border-radius: 50%; }
    .dot-online { background: var(--success); box-shadow: 0 0 8px var(--success); }
    .dot-stale { background: var(--warning); }
    .dot-offline { background: var(--danger); }
    
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 1rem; margin-bottom: 1.5rem; }
    .card {
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 0.5rem;
      padding: 1rem;
    }
    .card-title { font-size: 0.8rem; font-weight: 600; color: var(--text-muted); text-transform: uppercase; margin-bottom: 0.5rem; }
    .card-value { font-size: 1.5rem; font-weight: 700; font-family: var(--font-mono); }
    .card-sub { font-size: 0.85rem; color: var(--text-muted); margin-top: 0.25rem; }
    
    .main-layout { display: grid; grid-template-columns: 1fr 1fr; gap: 1.5rem; margin-bottom: 1.5rem; }
    @media (max-width: 900px) { .main-layout { grid-template-columns: 1fr; } }
    
    canvas {
      width: 100%;
      height: 380px;
      background: #090d16;
      border: 1px solid var(--border);
      border-radius: 0.5rem;
    }
    
    .table-container {
      max-height: 380px;
      overflow-y: auto;
      border: 1px solid var(--border);
      border-radius: 0.5rem;
    }
    table { width: 100%; border-collapse: collapse; text-align: left; font-size: 0.9rem; }
    th { background: #131d2e; color: var(--text-muted); padding: 0.6rem 0.8rem; position: sticky; top: 0; }
    td { padding: 0.6rem 0.8rem; border-top: 1px solid var(--border); }
    tr:hover { background: #24344d; cursor: pointer; }
    
    .severity-high { color: var(--danger); font-weight: 600; }
    .severity-medium { color: var(--warning); font-weight: 600; }
    .severity-low { color: var(--success); font-weight: 600; }
    
    .details-box {
      margin-top: 1.5rem;
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 0.5rem;
      padding: 1rem;
    }
    pre {
      background: #090d16;
      padding: 1rem;
      border-radius: 0.375rem;
      overflow-x: auto;
      font-family: var(--font-mono);
      font-size: 0.85rem;
      color: #38bdf8;
    }
    .markdown-view {
      background: #090d16;
      padding: 1.5rem;
      border-radius: 0.375rem;
      border: 1px solid var(--border);
      color: #e2e8f0;
      white-space: pre-wrap;
      font-family: var(--font-mono);
      font-size: 0.9rem;
      max-height: 400px;
      overflow-y: auto;
    }
  </style>
</head>
<body>
  <header>
    <div>
      <h1>Agentic Game QA - Live Telemetry & Oracle Dashboard</h1>
      <p style="color: var(--text-muted); font-size: 0.9rem;">Unity 6 2D Game &bull; Python Testing Agent Bridge</p>
    </div>
    <div id="bridgeBadge" class="badge">
      <span id="bridgeDot" class="status-dot dot-offline"></span>
      <span id="bridgeText">Connecting...</span>
    </div>
  </header>

  <section class="grid">
    <div class="card">
      <div class="card-title">Player Position</div>
      <div id="playerPos" class="card-value">(0.00, 0.00)</div>
      <div id="playerVel" class="card-sub">Velocity: (0.00, 0.00)</div>
    </div>
    <div class="card">
      <div class="card-title">Active AI Command</div>
      <div id="activeCmd" class="card-value" style="color: var(--accent);">STOP</div>
      <div id="cmdAge" class="card-sub">Last updated: -</div>
    </div>
    <div class="card">
      <div class="card-title">Game Objectives</div>
      <div id="objectivesStatus" class="card-value" style="font-size: 1.1rem; line-height: 1.6;">
        Key: <span id="hasKeyBadge">[ ]</span> &bull; B1: <span id="b1Badge">[ ]</span><br>
        B2: <span id="b2Badge">[ ]</span> &bull; Exit: <span id="exitBadge">LOCKED</span>
      </div>
    </div>
    <div class="card">
      <div class="card-title">Watchdog Anomalies</div>
      <div id="anomalyCount" class="card-value" style="color: var(--danger);">0</div>
      <div id="reportsCount" class="card-sub">0 QA tickets generated</div>
    </div>
  </section>

  <div class="main-layout">
    <div class="card">
      <div class="card-title">Exploration Minimap & Trail</div>
      <canvas id="arenaCanvas" width="600" height="400"></canvas>
    </div>

    <div class="card">
      <div class="card-title">Watchdog Anomalies & Violations</div>
      <div class="table-container">
        <table>
          <thead>
            <tr>
              <th>Anomaly ID</th>
              <th>Rule</th>
              <th>Status</th>
              <th>Severity</th>
            </tr>
          </thead>
          <tbody id="anomalyTableBody">
            <tr><td colspan="4" style="text-align:center; color: var(--text-muted);">No anomalies detected yet.</td></tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>

  <section class="details-box">
    <div class="card-title" id="inspectorTitle">Evidence / Report Inspector (Click an anomaly or report below)</div>
    <div id="inspectorContent" class="markdown-view">Select an anomaly record or run a QA report generator to inspect frozen JSON evidence and Markdown QA tickets.</div>
  </section>

  <script>
    const canvas = document.getElementById('arenaCanvas');
    const ctx = canvas.getContext('2d');
    const trail = [];
    const MAX_TRAIL = 120;

    async function pollStatus() {
      try {
        const res = await fetch('/api/status');
        const data = await res.json();
        updateUI(data);
      } catch (err) {
        setOffline();
      }
    }

    function setOffline() {
      document.getElementById('bridgeDot').className = 'status-dot dot-offline';
      document.getElementById('bridgeText').innerText = 'Bridge Offline';
    }

    function updateUI(data) {
      // Bridge status
      const dot = document.getElementById('bridgeDot');
      const text = document.getElementById('bridgeText');
      if (data.is_fresh) {
        dot.className = 'status-dot dot-online';
        text.innerText = 'Live (' + data.seq + ' ticks)';
      } else if (data.has_state) {
        dot.className = 'status-dot dot-stale';
        text.innerText = 'Telemetry Idle';
      } else {
        dot.className = 'status-dot dot-offline';
        text.innerText = 'Waiting for Unity...';
      }

      // Player & Command
      if (data.state) {
        const x = parseFloat(data.state.playerX || 0).toFixed(2);
        const y = parseFloat(data.state.playerY || 0).toFixed(2);
        document.getElementById('playerPos').innerText = `(${x}, ${y})`;

        const vx = parseFloat(data.state.velocityX || 0).toFixed(2);
        const vy = parseFloat(data.state.velocityY || 0).toFixed(2);
        document.getElementById('playerVel').innerText = `Velocity: (${vx}, ${vy})`;

        trail.push({x: parseFloat(data.state.playerX || 0), y: parseFloat(data.state.playerY || 0)});
        if (trail.length > MAX_TRAIL) trail.shift();

        // Objectives
        document.getElementById('hasKeyBadge').innerText = data.state.hasKey ? '[COLLECTED]' : '[ ]';
        document.getElementById('hasKeyBadge').style.color = data.state.hasKey ? 'var(--success)' : 'var(--text-muted)';

        document.getElementById('b1Badge').innerText = data.state.button1Pressed ? '[PRESSED]' : '[ ]';
        document.getElementById('b1Badge').style.color = data.state.button1Pressed ? 'var(--success)' : 'var(--text-muted)';

        document.getElementById('b2Badge').innerText = data.state.button2Pressed ? '[PRESSED]' : '[ ]';
        document.getElementById('b2Badge').style.color = data.state.button2Pressed ? 'var(--success)' : 'var(--text-muted)';

        document.getElementById('exitBadge').innerText = data.state.exitUnlocked ? 'UNLOCKED' : 'LOCKED';
        document.getElementById('exitBadge').style.color = data.state.exitUnlocked ? 'var(--success)' : 'var(--danger)';
      }

      document.getElementById('activeCmd').innerText = data.last_command || 'STOP';
      document.getElementById('cmdAge').innerText = 'Heartbeat: ' + (data.command_age_sec !== null ? data.command_age_sec.toFixed(1) + 's ago' : '-');

      // Anomalies count
      const anomCount = (data.anomalies || []).length;
      document.getElementById('anomalyCount').innerText = anomCount;
      document.getElementById('reportsCount').innerText = (data.reports || []).length + ' QA tickets available';

      // Anomaly table
      const tbody = document.getElementById('anomalyTableBody');
      if (anomCount > 0) {
        tbody.innerHTML = '';
        data.anomalies.slice().reverse().forEach(anom => {
          const tr = document.createElement('tr');
          const sevClass = anom.severity === 'high' ? 'severity-high' : (anom.severity === 'medium' ? 'severity-medium' : 'severity-low');
          tr.innerHTML = `
            <td><code>${anom.anomalyId || anom.id}</code></td>
            <td><strong>${anom.ruleId || 'RULE'}</strong></td>
            <td>${anom.detectionStatus || 'confirmed'}</td>
            <td class="${sevClass}">${(anom.severity || 'high').toUpperCase()}</td>
          `;
          tr.onclick = () => loadEvidence(anom.anomalyId || anom.id);
          tbody.appendChild(tr);
        });
      }

      drawMinimap(data.state);
    }

    function drawMinimap(state) {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      const cx = canvas.width / 2;
      const cy = canvas.height / 2;
      const scale = 22; // scale world units to pixels

      // Grid
      ctx.strokeStyle = '#1e293b';
      ctx.lineWidth = 1;
      for (let x = 0; x < canvas.width; x += 30) {
        ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, canvas.height); ctx.stroke();
      }
      for (let y = 0; y < canvas.height; y += 30) {
        ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(canvas.width, y); ctx.stroke();
      }

      // Objective markers (if available in state)
      if (state) {
        if (state.keyPresent && state.keyX !== undefined) {
          drawMarker(cx + state.keyX * scale, cy - state.keyY * scale, '#eab308', 'KEY');
        }
        if (state.button1X !== undefined) {
          drawMarker(cx + state.button1X * scale, cy - state.button1Y * scale, '#f97316', 'B1');
        }
        if (state.button2X !== undefined) {
          drawMarker(cx + state.button2X * scale, cy - state.button2Y * scale, '#f97316', 'B2');
        }
        if (state.exitX !== undefined) {
          drawMarker(cx + state.exitX * scale, cy - state.exitY * scale, state.exitUnlocked ? '#22c55e' : '#ef4444', 'EXIT');
        }
      }

      // Exploration trail
      if (trail.length > 1) {
        ctx.beginPath();
        ctx.strokeStyle = '#0284c7';
        ctx.lineWidth = 2;
        trail.forEach((pt, i) => {
          const px = cx + pt.x * scale;
          const py = cy - pt.y * scale;
          if (i === 0) ctx.moveTo(px, py);
          else ctx.lineTo(px, py);
        });
        ctx.stroke();
      }

      // Current player avatar
      if (state && state.playerX !== undefined) {
        const px = cx + state.playerX * scale;
        const py = cy - state.playerY * scale;
        ctx.fillStyle = '#38bdf8';
        ctx.beginPath();
        ctx.arc(px, py, 7, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = '#ffffff';
        ctx.lineWidth = 2;
        ctx.stroke();

        ctx.fillStyle = '#ffffff';
        ctx.font = '10px monospace';
        ctx.fillText('PLAYER', px + 10, py - 4);
      }
    }

    function drawMarker(x, y, color, label) {
      ctx.fillStyle = color;
      ctx.fillRect(x - 6, y - 6, 12, 12);
      ctx.fillStyle = '#ffffff';
      ctx.font = '10px monospace';
      ctx.fillText(label, x + 8, y + 4);
    }

    async function loadEvidence(id) {
      try {
        const res = await fetch('/api/evidence?id=' + encodeURIComponent(id));
        const data = await res.json();
        document.getElementById('inspectorTitle').innerText = 'Frozen Evidence: ' + id;
        document.getElementById('inspectorContent').innerHTML = '<pre>' + JSON.stringify(data, null, 2) + '</pre>';
      } catch (err) {
        console.error(err);
      }
    }

    setInterval(pollStatus, 800);
    pollStatus();
  </script>
</body>
</html>
"""


class DashboardRequestHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass  # Quiet logging

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path in ("/", "/index.html", "/figma"):
            figma_path = os.path.join(_DIR, "figma_dashboard.html")
            if os.path.isfile(figma_path):
                with open(figma_path, "rb") as f:
                    content = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(content)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(HTML_TEMPLATE.encode("utf-8"))
            return

        if path == "/api/status":
            self.handle_api_status()
            return

        if path == "/api/evidence":
            self.handle_api_evidence(parsed.query)
            return

        if path == "/api/report":
            self.handle_api_report(parsed.query)
            return

        self.send_error(404, "Not Found")

    def handle_api_status(self) -> None:
        bridge_dir = paths.bridge_dir()
        state_log = paths.state_log_path()
        cmd_file = paths.command_file_path()
        anom_log = paths.anomaly_log_path()
        evidence_dir = paths.evidence_dir()
        reports_dir = paths.reports_dir()

        reader = jsonl_reader.JsonlStateReader(state_log)
        last_state = reader.read_last_state()

        last_command = "STOP"
        cmd_age: Optional[float] = None
        if os.path.isfile(cmd_file):
            try:
                mtime = os.path.getmtime(cmd_file)
                cmd_age = time.time() - mtime
                with open(cmd_file, "r", encoding="utf-8") as f:
                    last_command = f.read().strip()
            except OSError:
                pass

        state_mtime = os.path.getmtime(state_log) if os.path.isfile(state_log) else 0
        state_age = time.time() - state_mtime if state_mtime else None
        is_fresh = last_state is not None and (state_age is not None and state_age < 3.0)

        # Collect anomalies
        anomalies = []
        if os.path.isfile(anom_log):
            try:
                anomalies = anomaly_processor.load_jsonl_records(anom_log)
            except Exception:
                pass

        # If evidence dir has files not in anom_log
        if os.path.isdir(evidence_dir):
            for fname in os.listdir(evidence_dir):
                if fname.endswith(".json") and not fname.startswith("."):
                    anom_id = fname[:-5]
                    if not any(a.get("anomalyId") == anom_id for a in anomalies):
                        try:
                            payload = anomaly_processor.load_json_object(os.path.join(evidence_dir, fname))
                            anomalies.append(payload)
                        except Exception:
                            pass

        reports = []
        if os.path.isdir(reports_dir):
            reports = [f for f in os.listdir(reports_dir) if f.endswith(".md")]

        payload = {
            "bridge_dir": bridge_dir,
            "has_state": last_state is not None,
            "is_fresh": is_fresh,
            "seq": last_state.get("seq") if last_state else 0,
            "state": last_state,
            "last_command": last_command,
            "command_age_sec": cmd_age,
            "anomalies": anomalies,
            "reports": reports,
            "server_time": time.time(),
        }

        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(json.dumps(payload).encode("utf-8"))

    def handle_api_evidence(self, query_str: str) -> None:
        qs = urllib.parse.parse_qs(query_str)
        anom_id = qs.get("id", [""])[0]
        evidence_file = os.path.join(paths.evidence_dir(), f"{anom_id}.json")
        if not os.path.isfile(evidence_file):
            # check anomaly log
            records = anomaly_processor.load_jsonl_records(paths.anomaly_log_path())
            match = next((r for r in records if r.get("anomalyId") == anom_id), None)
            if match:
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(match).encode("utf-8"))
                return
            self.send_error(404, "Evidence file not found")
            return

        try:
            with open(evidence_file, "r", encoding="utf-8") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(data.encode("utf-8"))
        except OSError:
            self.send_error(500, "Could not read evidence")

    def handle_api_report(self, query_str: str) -> None:
        qs = urllib.parse.parse_qs(query_str)
        report_name = qs.get("file", [""])[0]
        report_file = os.path.join(paths.reports_dir(), report_name)
        if not os.path.isfile(report_file):
            self.send_error(404, "Report not found")
            return
        try:
            with open(report_file, "r", encoding="utf-8") as f:
                content = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(content.encode("utf-8"))
        except OSError:
            self.send_error(500, "Could not read report")


def run_dashboard(port: int = PORT) -> None:
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("127.0.0.1", port), DashboardRequestHandler) as httpd:
        print(f"[dashboard] Serving live QA dashboard at http://127.0.0.1:{port}")
        print("[dashboard] Press Ctrl+C to terminate the dashboard.")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n[dashboard] Stopped.")


if __name__ == "__main__":
    run_dashboard()
