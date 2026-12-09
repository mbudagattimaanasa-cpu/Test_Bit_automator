# TEST_BIT Automator — AI Agent for Automated Game Testing & Reproducible Bug Detection

An automated QA framework for 2D Unity games combining autonomous exploration agents, real-time invariant watchdogs, reproducible evidence capture, and a live browser telemetry dashboard.

## Key Features
- **Three Testing Modes**
  - **Utility-Scoring Agent:** Guides exploration using tunable `Novelty`, `Proximity`, and `VisitPenalty` weights.
  - **Random Fuzzing Agent:** Uniform random baseline (`rng.choice`) for statistical comparison.
  - **Human Playtest:** Direct Unity or browser WASD playtesting with live map, heatmap, and telemetry tracking.
- **Live Telemetry Dashboard (`dashboard.html`)**
  - Real-time 2D level map (`UNITY_GAME_VIEW`), visitation heatmap (`VISITATION_HEATMAP`), and live command/state stream (`TELEMETRY_STREAM`).
  - **`[ PATH ] beta`:** Multi-project switcher to open and manage additional 2D Unity project paths in separate dashboard tabs.
- **Watchdog Oracles & Automated QA Tickets**
  - Detects `KEY_STATE_FAILURE`, `BUTTON_STATE_FAILURE`, `INVALID_EXIT_UNLOCK`, `HUD_STATE_MISMATCH`, and `BOUNDARY_VIOLATION`.
  - Automatically normalizes `bridge/bug_reports.jsonl` into `evidence/ANOM-live-*.json` and renders structured `EVIDENCE JSON` and `QA TICKET MD` reports.

## Data Flow
```text
Unity (C# Detectors & Logger)
  -> bridge/*.jsonl
  -> python/local_bridge.py & python/anomaly_processor.py
  -> evidence/*.json & reports/BUG_*.md
  -> dashboard.html (app.js + mapRenderer.js)
```

## Local Quick Start
1. **Install Python dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
2. **Start the local bridge server:**
   ```bash
   python python/local_bridge.py
   ```
3. **Open the dashboard:**
   Serve `dashboard.html` locally (e.g., VS Code Live Server on `http://127.0.0.1:5500/dashboard.html`), click **`[ BRIDGE ]`** to confirm `LIVE SYSTEM // ONLINE`, start Unity Play Mode, choose an agent mode, and click **`[ PLAY ]`**.

## Verification & Benchmarks
```bash
node --check app.js
pytest python/tests -q
python verify_agents.py
```
- `pytest python/tests -q`: Runs unit and integration tests across the bridge, JSONL reader, anomaly processor, and utility agent.
- `verify_agents.py`: Runs 1,500-tick single-run checks and a 20-run statistical comparison between the Utility-Scoring and Random Fuzzing agents.

## Project Structure
- `dashboard.html`, `app.js`, `mapRenderer.js` — Web dashboard and 2D canvas renderer
- `python/` — Local HTTP bridge (`local_bridge.py`), testing agents (`utility_agent.py`, `random_tester.py`), and anomaly/report pipeline (`anomaly_processor.py`, `gemini_bug_reporter.py`)
- `unity/` — Unity C# detectors, state logger, and bridge scripts
- `evidence/` & `reports/` — Snapshot level geometry, heatmap data, anomaly JSONs, and generated QA tickets
- `vercel.json` — Static deployment rewrite routing `/` to `/dashboard.html`
