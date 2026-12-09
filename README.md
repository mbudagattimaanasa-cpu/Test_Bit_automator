# Lightweight Automated Testing for 2D Games
## Agent-Based Exploration with Rule-Driven Watchdog Oracles

An automated game-testing system connecting external Python exploration agents to a Unity 6 2D game via a reliable, file-based command and telemetry bridge.

---

## 1. System Architecture

```
Python Testing Agents (Random / Utility)
       │  Writes ai_command.txt (MOVE_*, STOP)
       ▼
Shared Bridge Directory (bridge/)
       ▲
       │  Reads ai_command.txt & Writes game_state_log.jsonl
       ▼
Unity 6 Game (C:\MiniProject\My project\Assets\Scenes\Level_01.unity)
       │
       ├── PlayerMovement.cs (Physics2D + AI Control)
       ├── GameStateLogger.cs (0.25s Telemetry Stream)
       └── AnomalyDetector.cs + BoundaryOracle.cs (Rule-Driven Oracles)
               │
               ▼ Emits frozen evidence JSON & anomalies.jsonl
Evidence Directory (evidence/<anomalyId>.json)
       │
       ▼ Processed by Python anomaly_processor.py
Python QA Reporter (gemini_bug_reporter.py)
       │
       ▼ Generates Markdown QA tickets (Local or Gemini-powered)
Reports Directory (reports/BUG_<anomalyId>.md)
```

---

## 2. Project Directory Structure

```
C:\MiniProject\
├── My project/                         # Unity 6 Game Project
│   ├── Assets/
│   │   ├── Scenes/
│   │   │   ├── Level_01.unity          # Primary playable 2D game scene
│   │   │   └── SampleScene.unity
│   │   ├── StreamingAssets/
│   │   │   └── bridge_path.txt         # Points Unity to shared bridge
│   │   ├── AICommandBridge.cs          # Polling reader for ai_command.txt
│   │   ├── GameStateLogger.cs          # Enriched telemetry logger (JSONL)
│   │   ├── AnomalyDetector.cs          # C# Watchdog Oracles
│   │   ├── BoundryOracle.cs            # Forbidden zone wall-clip detector
│   │   ├── BugManager.cs               # Seeded bug toggles (F1-F5 / Inspector)
│   │   ├── BugReportManeger.cs         # Legacy bug report manager
│   │   ├── ActionLogger.cs             # Input action transition logger
│   │   ├── EvidenceBuffer.cs           # Rolling history buffer for evidence
│   │   ├── SimpleJson.cs               # Zero-dependency JSON builder
│   │   └── BridgePaths.cs              # Bridge path resolver
│   └── ProjectSettings/
│       └── EditorBuildSettings.asset   # Configured for Level_01.unity
│
└── Testing_Agent/Gaming-Agent/         # Python Testing & SQA System
    ├── bridge/                         # Runtime shared bridge files
    │   ├── ai_command.txt              # Atomic command file (Python -> Unity)
    │   ├── game_state_log.jsonl        # Live telemetry stream (Unity -> Python)
    │   └── anomalies.jsonl             # Anomaly detections log
    ├── evidence/                       # Frozen anomaly evidence JSON payloads
    ├── reports/                        # Generated Markdown QA tickets
    ├── dashboard.py                    # Zero-dependency live web dashboard (HTTP)
    ├── streamlit_app.py                # Optional Streamlit dashboard
    ├── run_demo.bat                    # One-click Windows demo launcher
    ├── python/
    │   ├── random_tester.py            # Baseline random testing agent
    │   ├── utility_agent.py            # Heuristic exploration agent (Novelty + Proximity)
    │   ├── run_utility_agent.py        # Utility agent execution loop & heartbeat
    │   ├── command_bridge.py           # Atomic file command writer
    │   ├── jsonl_reader.py             # Bounded-memory reverse tail reader
    │   ├── anomaly_processor.py        # Evidence collector and indexer
    │   ├── gemini_bug_reporter.py      # Markdown QA report generator (Local/Gemini)
    │   ├── paths.py                    # Cross-platform path resolution
    │   └── tests/                      # Automated test suite (30 unit tests)
    └── requirements.txt                # Optional dependencies
```

---

## 3. Communication Bridge Protocol

- **Shared Directory**: `Testing_Agent/Gaming-Agent/bridge/`
- **Commands File (`ai_command.txt`)**:
  - Tokens: `MOVE_UP`, `MOVE_DOWN`, `MOVE_LEFT`, `MOVE_RIGHT`, `STOP`, `MANUAL`.
  - Python atomically updates the file using temporary files (`tempfile.mkstemp` + `os.replace`).
  - Unity polls the file every 100ms and controls `PlayerMovement`.
  - Heartbeat & Safety: If telemetry freezes for >3.0s, Python automatically writes `STOP`.
- **Telemetry File (`game_state_log.jsonl`)**:
  - Emitted every 250ms by `GameStateLogger.cs`.
  - Schema: `seq`, `timestamp`, `playerX`, `playerY`, `velocityX`, `velocityY`, `hasKey`, `button1Pressed`, `button2Pressed`, `exitUnlocked`, `aiControlEnabled`, `hudShowsKeyCollected`, `keyPresent`, `keyX`, `keyY`, `button1X`, `button1Y`, `button2X`, `button2Y`, `exitX`, `exitY`, `command`.

---

## 4. Rule-Driven Watchdog Oracles

Implemented in `AnomalyDetector.cs` and `BoundryOracle.cs`:

| Rule ID | Invariant / Expected Behavior | Detection Logic & Threshold | Severity | Detection Status |
|---|---|---|---|---|
| `MOVEMENT_STUCK` | Player must make physical progress when a movement command is active. | Distance moved < 0.08 units over 2.5s without physical wall collision in front. | Medium | `suspected_timeout` |
| `KEY_STATE_FAILURE` | Colliding with key must transition `player.hasKey` to `true`. | Key trigger contacted, but `hasKey` remains false on next frame. | High | `confirmed` |
| `BUTTON_STATE_FAILURE` | Colliding with a button must set `button.isPressed` to `true`. | Button trigger contacted, but `isPressed` remains false on next frame. | High | `confirmed` |
| `INVALID_EXIT_UNLOCK` | Exit door must only unlock when key and both buttons are activated. | `exitUnlocked == true` while `hasKey && button1Pressed && button2Pressed` is false. | High | `confirmed` |
| `HUD_STATE_MISMATCH` | HUD text must accurately reflect real game variables. | `gameManager.hudShowsKeyCollected != player.hasKey`. | Medium | `confirmed` |
| `BOUNDARY_VIOLATION` | Player must not clip through walls into forbidden areas. | Trigger zone `FORBIDDEN_ZONE_A` entered (enabled by `collisionBug`). | High | `confirmed` |

---

## 5. Seeded Bugs & Evaluation

Toggled via `BugManager.cs` inspector fields or runtime scripts:

1. **Key Pickup Bug (`keyPickupBug`)**: Key object disappears upon contact, but `player.hasKey` stays `false`. Triggers `KEY_STATE_FAILURE`.
2. **Button State Bug (`buttonStateBug`)**: Button is stepped on, but `isPressed` stays `false`. Triggers `BUTTON_STATE_FAILURE`.
3. **Exit Unlock Bug (`exitUnlockBug`)**: Exit unlocks as soon as key is picked up, ignoring buttons. Triggers `INVALID_EXIT_UNLOCK`.
4. **Collision Bug (`collisionBug`)**: Wall colliders are disabled, allowing the agent to clip out of bounds into `FORBIDDEN_ZONE_A`. Triggers `BOUNDARY_VIOLATION`.
5. **HUD State Bug (`hudStateBug`)**: HUD claims key is missing when collected (or vice-versa). Triggers `HUD_STATE_MISMATCH`.

---

## 6. Testing Agents

### Baseline Random Agent (`random_tester.py`)
- Selects uniformly from `MOVE_UP`, `MOVE_DOWN`, `MOVE_LEFT`, `MOVE_RIGHT`, `STOP`.
- Supports `--seed` for reproducible test runs and `--max-actions` for bounded testing.

### Heuristic Utility-Based Agent (`utility_agent.py`)
- Evaluates candidate actions using a coordinate visit heatmap and target proximity:
  $$\text{Utility}(a) = (w_1 \times \text{Novelty}) + (w_2 \times \text{Proximity}) - (w_3 \times \text{VisitCount})$$
- Default weights: $w_1 = 1.0$ (Novelty), $w_2 = 1.2$ (Proximity), $w_3 = 0.35$ (Visit penalty).
- Dynamic objective prioritization:
  1. `KEY_01` (until collected)
  2. `B1` (until pressed)
  3. `B2` (until pressed)
  4. `EXIT_01` (once key and buttons are completed)
- Stall recovery: penalizes repeating stalled actions against obstacles and forces directional exploration.

---

## 7. Step-by-Step Demonstration Procedure

### Step 1: Open Unity Project in Play Mode
1. Launch Unity 6 (version `6000.0.83f1` or compatible).
2. Open project: `"C:\MiniProject\My project"`.
3. In Project window, open `Assets/Scenes/Level_01.unity`.
4. Click the **Play** button at the top of the editor.
5. Notice that `AICommandBridge` and `GameStateLogger` initialize and begin streaming to `Testing_Agent\Gaming-Agent\bridge\`.

### Step 2: Run One-Click Launcher or Terminal Agents
Double-click `run_demo.bat` in `C:\MiniProject\Testing_Agent\Gaming-Agent\` or run directly from the command line:

```powershell
cd C:\MiniProject\Testing_Agent\Gaming-Agent

# Run Utility Agent
python python/run_utility_agent.py

# Or Run Baseline Random Fuzzer
python python/random_tester.py --max-actions 50 --seed 42
```

In the Unity Play window, watch the player navigate the level autonomously.

### Step 3: Trigger a Seeded Bug & Observe Oracle Detection
In Unity's Hierarchy:
1. Select `BUG_MANAGER`.
2. Check `Exit Unlock Bug` (or `Key Pickup Bug`, `Collision Bug`, etc.).
3. The watchdog oracle in `AnomalyDetector.cs` immediately detects the invariant breach and logs:
   `ANOMALY DETECTED [INVALID_EXIT_UNLOCK]: Exit door unlocked while required objectives were incomplete.`
4. A frozen payload is written to `evidence/ANOM-...json`.

### Step 4: Generate Markdown QA Tickets
Run the QA report generator:
```powershell
python python/gemini_bug_reporter.py --all --local
```
Inspect the resulting reports in `reports/`:
```powershell
Get-ChildItem reports/*.md
```

### Step 5: Launch Live QA Dashboard
```powershell
python dashboard.py
```
Open **http://127.0.0.1:8050** in your browser to view:
- Live player coordinates, velocity, and AI command heartbeat.
- Real-time 2D minimap with player movement trail.
- Detected anomaly cards with severity ratings.
- Integrated inspector displaying frozen JSON evidence and Markdown QA tickets.

---

## 8. Automated Test Suite

Run the full automated test suite (30 unit & pipeline integration tests):
```powershell
python -m unittest discover -s python/tests
```
All tests run in standard library Python without third-party dependencies.
