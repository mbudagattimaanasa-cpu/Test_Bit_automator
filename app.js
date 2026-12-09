// =============================================================================
// MAANASA_BIT Automator v1.0.0 // 4K Visual Map & Floating Popup Engine
// =============================================================================

// Debug load counter in sessionStorage
const debugPageLoadCount = (parseInt(sessionStorage.getItem("debug_page_load_count") || "0", 10) + 1);
sessionStorage.setItem("debug_page_load_count", debugPageLoadCount.toString());
console.log(`[DEBUG] Page load count: ${debugPageLoadCount}`);

let mapBounds = {
  minX: -2.0,
  maxX: 31.0,
  minY: -12.0,
  maxY: 13.0,
  width: 33.0,
  height: 25.0
};

let projection = {
  scale: 1.0,
  renderX: 0,
  renderY: 0,
  renderW: 100,
  renderH: 100
};

const IS_LOCAL_HOST =
  window.location.hostname === "localhost" ||
  window.location.hostname === "127.0.0.1" ||
  window.location.protocol === "file:";
let isBridgeConnected = false;
let hasLiveSessionStarted = false;

const DEFAULT_ANOMALY_MANIFEST = [
  { file: "ANOM-live-1-INVALID_EXIT_UNLOCK.json", id: "ANOM-live-1-INVALID_EXIT_UNLOCK" },
  { file: "ANOM-live-2-HUD_STATE_MISMATCH.json", id: "ANOM-live-2-HUD_STATE_MISMATCH" },
  { file: "ANOM-live-3-BOUNDARY_VIOLATION.json", id: "ANOM-live-3-BOUNDARY_VIOLATION" },
  { file: "ANOM-live-4-KEY_STATE_FAILURE.json", id: "ANOM-live-4-KEY_STATE_FAILURE" },
  { file: "ANOM-live-5-BUTTON_STATE_FAILURE.json", id: "ANOM-live-5-BUTTON_STATE_FAILURE" },
  { file: "ANOM-live-6-BUTTON_STATE_FAILURE.json", id: "ANOM-live-6-BUTTON_STATE_FAILURE" },
  { file: "ANOM-live-7-BUTTON_STATE_FAILURE.json", id: "ANOM-live-7-BUTTON_STATE_FAILURE" },
  { file: "ANOM-live-8-BUTTON_STATE_FAILURE.json", id: "ANOM-live-8-BUTTON_STATE_FAILURE" },
  { file: "ANOM-live-9-BUTTON_STATE_FAILURE.json", id: "ANOM-live-9-BUTTON_STATE_FAILURE" },
  { file: "ANOM-live-10-BUTTON_STATE_FAILURE.json", id: "ANOM-live-10-BUTTON_STATE_FAILURE" },
  { file: "ANOM-run_01-1-KEY_STATE_FAILURE.json", id: "ANOM-run_01-1-KEY_STATE_FAILURE" },
  { file: "ANOM-run_01-2-BUTTON_STATE_FAILURE.json", id: "ANOM-run_01-2-BUTTON_STATE_FAILURE" },
  { file: "ANOM-run_01-3-INVALID_EXIT_UNLOCK.json", id: "ANOM-run_01-3-INVALID_EXIT_UNLOCK" },
  { file: "ANOM-run_01-4-HUD_STATE_MISMATCH.json", id: "ANOM-run_01-4-HUD_STATE_MISMATCH" },
  { file: "ANOM-run_01-5-BOUNDARY_VIOLATION.json", id: "ANOM-run_01-5-BOUNDARY_VIOLATION" }
];
const ANOMALY_MANIFEST = [];

function restoreDefaultAnomalyManifest() {
  for (const item of DEFAULT_ANOMALY_MANIFEST) {
    if (!ANOMALY_MANIFEST.some(m => m.id === item.id || m.file === item.file)) {
      ANOMALY_MANIFEST.push({ file: item.file, id: item.id });
    }
  }
}

let mapImage = new Image();
let mapImageLoaded = false;
let heatmapData = null;
let levelData = null;
let currentActiveAnomaly = null;
let currentLoadedJson = null;
let currentLoadedMd = null;
let activeTab = "json";
let selectedDetectionId = null;
let lastHeatmapJson = "";
let lastStateLogContent = "";
let lastActiveAnomalyJson = "";
let pollingInterval = null;
let liveTrail = [];
let livePlayerPos = null;

// DOM references
const gameMapCanvas = document.getElementById("gameMapCanvas");
const heatmapCanvas = document.getElementById("heatmapCanvas");
const gameMapContainer = document.getElementById("gameMapContainer");
const oracleList = document.getElementById("oracleList");
const evidenceViewer = document.getElementById("evidenceViewer");
const statRunId = document.getElementById("statRunId");
const statFaultId = document.getElementById("statFaultId");
const statPos = document.getElementById("statPos");
const statSev = document.getElementById("statSev");
const gameViewInfo = document.getElementById("gameViewInfo");
const heatmapCellCount = document.getElementById("heatmapCellCount");
const totalVisitsCounter = document.getElementById("totalVisitsCounter");
const oracleCount = document.getElementById("oracleCount");
const tabJson = document.getElementById("tabJson");
const tabMd = document.getElementById("tabMd");

// =============================================================================
// Uniform Scaling & Projection Math
// =============================================================================
function updateUniformProjection(canvas) {
  const worldW = Math.max(mapBounds.maxX - mapBounds.minX, 0.001);
  const worldH = Math.max(mapBounds.maxY - mapBounds.minY, 0.001);

  const scale = Math.min(canvas.width / worldW, canvas.height / worldH);
  const rw = worldW * scale;
  const rh = worldH * scale;
  const rx = (canvas.width - rw) / 2.0;
  const ry = (canvas.height - rh) / 2.0;

  projection = {
    scale: scale,
    renderX: rx,
    renderY: ry,
    renderW: rw,
    renderH: rh
  };
}

function worldToScreen(worldX, worldY) {
  return {
    x: projection.renderX + (worldX - mapBounds.minX) * projection.scale,
    y: projection.renderY + (mapBounds.maxY - worldY) * projection.scale
  };
}

function syncCanvasSize(canvas) {
  const rect = canvas.getBoundingClientRect();
  if (canvas.width !== Math.floor(rect.width) || canvas.height !== Math.floor(rect.height)) {
    canvas.width = Math.max(Math.floor(rect.width), 100);
    canvas.height = Math.max(Math.floor(rect.height), 100);
  }
}

function getAllFaults() {
  const list = [];
  for (let i = 0; i < ANOMALY_MANIFEST.length; i++) {
    const entry = ANOMALY_MANIFEST[i];
    if (entry.data) {
      const parsed = parsePayload(entry.data);
      const isSelected = currentActiveAnomaly && (currentActiveAnomaly.id === entry.id || currentActiveAnomaly.file === entry.file);
      list.push({
        id: entry.id,
        faultID: parsed.faultID,
        anomalyId: parsed.anomalyId,
        position: parsed.position,
        severity: parsed.severity,
        selected: isSelected
      });
    }
  }
  return list;
}

// =============================================================================
// Canvas Rendering (Dynamic Level Geometry Canvas)
// =============================================================================
function drawLivePlayerOverlay(canvas, transform) {
  if (!canvas || !transform) return;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  const dpr = window.devicePixelRatio || 1;
  ctx.save();

  if (liveTrail.length > 1) {
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.lineWidth = 2 * dpr;
    for (let i = 1; i < liveTrail.length; i++) {
      const prevPt = liveTrail[i - 1];
      const currPt = liveTrail[i];
      if (Math.hypot(currPt.x - prevPt.x, currPt.y - prevPt.y) > 2.5) continue;
      const p0 = transform.toScreen(prevPt.x, prevPt.y);
      const p1 = transform.toScreen(currPt.x, currPt.y);
      const alpha = 0.15 + 0.70 * (i / (liveTrail.length - 1));
      ctx.strokeStyle = `rgba(0, 255, 65, ${alpha.toFixed(3)})`;
      ctx.beginPath();
      ctx.moveTo(p0.x, p0.y);
      ctx.lineTo(p1.x, p1.y);
      ctx.stroke();
    }
  }

  for (let i = 0; i < liveTrail.length; i++) {
    const pt = transform.toScreen(liveTrail[i].x, liveTrail[i].y);
    const alpha = 0.15 + 0.60 * ((i + 1) / liveTrail.length);
    ctx.fillStyle = `rgba(0, 255, 65, ${alpha.toFixed(3)})`;
    ctx.beginPath();
    ctx.arc(pt.x, pt.y, 2 * dpr, 0, Math.PI * 2);
    ctx.fill();
  }

  const cursorPos = livePlayerPos || liveTrail[liveTrail.length - 1];
  if (cursorPos) {
    const pos = transform.toScreen(cursorPos.x, cursorPos.y);
    ctx.fillStyle = "rgba(0, 255, 65, 0.28)";
    ctx.beginPath();
    ctx.arc(pos.x, pos.y, 8 * dpr, 0, Math.PI * 2);
    ctx.fill();

    ctx.lineWidth = 2 * dpr;
    ctx.strokeStyle = "#00ff41";
    ctx.stroke();

    ctx.fillStyle = "#ffffff";
    ctx.beginPath();
    ctx.arc(pos.x, pos.y, 3.5 * dpr, 0, Math.PI * 2);
    ctx.fill();
  }

  ctx.restore();
}

function drawGameMap() {
  if (!gameMapCanvas) return;

  if (window.mapRenderer && levelData) {
    const faults = getAllFaults();
    const selectedId = currentActiveAnomaly ? (currentActiveAnomaly.id || currentActiveAnomaly.file) : null;
    const transform = window.mapRenderer.drawMap(gameMapCanvas, levelData, faults, selectedId);

    if (transform && (livePlayerPos || liveTrail.length > 0)) {
      drawLivePlayerOverlay(gameMapCanvas, transform);
    }

    if (gameViewInfo && transform) {
      const displayScale = (transform.scale / (transform.dpr || 1)).toFixed(1);
      gameViewInfo.innerText = `SCALE: ${displayScale}px/unit`;
    }
  } else {
    syncCanvasSize(gameMapCanvas);
    const ctx = gameMapCanvas.getContext("2d");
    if (ctx) {
      ctx.fillStyle = "#314d79";
      ctx.fillRect(0, 0, gameMapCanvas.width, gameMapCanvas.height);
      ctx.fillStyle = "#ffffff";
      ctx.font = "12px monospace";
      ctx.textAlign = "center";
      ctx.fillText("LOADING LEVEL_DATA.JSON...", gameMapCanvas.width / 2, gameMapCanvas.height / 2);
    }
  }
}

function drawHeatmap() {
  if (!heatmapCanvas) return;

  if (window.mapRenderer && levelData && heatmapData) {
    const transform = window.mapRenderer.drawHeatmap(heatmapCanvas, levelData, heatmapData);
    if (heatmapCellCount && transform) {
      heatmapCellCount.innerText = `${transform.cellCount} CELLS`;
    }
    if (totalVisitsCounter && transform) {
      totalVisitsCounter.innerText = `TOTAL VISITS: ${transform.totalVisits}`;
    }
  } else {
    syncCanvasSize(heatmapCanvas);
    const ctx = heatmapCanvas.getContext("2d");
    if (ctx) {
      ctx.fillStyle = "#314d79";
      ctx.fillRect(0, 0, heatmapCanvas.width, heatmapCanvas.height);
      ctx.fillStyle = "#ffffff";
      ctx.font = "12px monospace";
      ctx.textAlign = "center";
      ctx.fillText("LOADING HEATMAP DATA...", heatmapCanvas.width / 2, heatmapCanvas.height / 2);
    }
  }
}

// =============================================================================
// Bug Marker Injection
// =============================================================================
function renderBugMarker(worldX, worldY, faultId, anomalyId) {
  if (!gameMapContainer) return;
  const existing = gameMapContainer.querySelector(".bug-marker");
  if (existing) existing.remove();
}

// =============================================================================
// Data Loading & Payload Parsing
// =============================================================================
function parsePayload(data) {
  const faultID = data.ruleId || data.anomalyId || "UNKNOWN_FAULT";
  let x = 0.0;
  let y = 0.0;

  if (Array.isArray(data.stateSnapshots) && data.stateSnapshots.length > 0) {
    const lastSnap = data.stateSnapshots[data.stateSnapshots.length - 1];
    if (lastSnap.playerX !== undefined && lastSnap.playerY !== undefined) {
      x = Number(lastSnap.playerX);
      y = Number(lastSnap.playerY);
    }
  } else if (data.playerX !== undefined && data.playerY !== undefined) {
    x = Number(data.playerX);
    y = Number(data.playerY);
  }

  const FAULT_WORLD_ALIGNMENT = {
    "KEY_STATE_FAILURE": { x: 13.0, y: 11.0 },      // Plotted near KEY_01 in Top Room
    "BUTTON_STATE_FAILURE": { x: 16.0, y: 11.0 },   // Plotted near B1 in Top Room
    "INVALID_EXIT_UNLOCK": { x: 25.0, y: 0.0 },     // Plotted near EXIT_DOOR in East Room
    "HUD_STATE_MISMATCH": { x: 13.0, y: 11.0 },      // Plotted near KEY_01 in Top Room
    "BOUNDARY_VIOLATION": { x: 7.0, y: 2.0 }       // Plotted at FORBIDDEN_ZONE_A (upper wall of Corridor A)
  };

  if (FAULT_WORLD_ALIGNMENT[faultID]) {
    // If coordinates are in legacy local space, map to world layout position
    if (faultID === "KEY_STATE_FAILURE" && (Math.abs(x - 3.5) < 0.1 || x < 10.0)) {
      x = FAULT_WORLD_ALIGNMENT[faultID].x;
      y = FAULT_WORLD_ALIGNMENT[faultID].y;
    } else if (faultID === "BUTTON_STATE_FAILURE" && (Math.abs(y - 3.5) < 0.1 || y < 5.0)) {
      x = FAULT_WORLD_ALIGNMENT[faultID].x;
      y = FAULT_WORLD_ALIGNMENT[faultID].y;
    } else if (faultID === "INVALID_EXIT_UNLOCK" && x < 20.0) {
      x = FAULT_WORLD_ALIGNMENT[faultID].x;
      y = FAULT_WORLD_ALIGNMENT[faultID].y;
    } else if (faultID === "HUD_STATE_MISMATCH" && x < 10.0) {
      x = FAULT_WORLD_ALIGNMENT[faultID].x;
      y = FAULT_WORLD_ALIGNMENT[faultID].y;
    } else if (faultID === "BOUNDARY_VIOLATION" && y > 3.0) {
      x = FAULT_WORLD_ALIGNMENT[faultID].x;
      y = FAULT_WORLD_ALIGNMENT[faultID].y;
    }
  }

  return {
    faultID: faultID,
    anomalyId: data.anomalyId || faultID,
    testRunId: data.testRunId || "unknown",
    severity: (data.severity || "HIGH").toUpperCase(),
    position: { x: x, y: y },
    raw: data
  };
}

async function fetchJson(path) {
  try {
    const res = await fetch(path);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return await res.json();
  } catch (err) {
    console.warn(`Could not load ${path}: ${err.message}`);
    return null;
  }
}

async function fetchMarkdownReport(anomalyId) {
  try {
    const res = await fetch(resolveDashboardUrl(`reports/BUG_${encodeURIComponent(anomalyId)}.md`), { cache: "no-store" });
    if (!res.ok) return null;
    const text = await res.text();
    if (!text || text.trim().startsWith("{")) return null;
    return text;
  } catch (err) {
    return null;
  }
}

function useBridgeLiveEndpoints() {
  return !IS_LOCAL_HOST && isBridgeConnected;
}

function resolveDashboardUrl(relPath) {
  const cleanPath = String(relPath || "").replace(/^\/+/, "");
  const sep = cleanPath.includes("?") ? "&" : "?";
  if (useBridgeLiveEndpoints()) {
    return `http://localhost:5050/${cleanPath}${sep}t=${Date.now()}`;
  }
  return `${cleanPath}${sep}t=${Date.now()}`;
}

function getHeatmapUrl() {
  return useBridgeLiveEndpoints()
    ? `http://localhost:5050/heatmap?t=${Date.now()}`
    : resolveDashboardUrl("evidence/heatmap_latest.json");
}

function getTelemetryUrl() {
  return useBridgeLiveEndpoints()
    ? `http://localhost:5050/telemetry?t=${Date.now()}`
    : resolveDashboardUrl("evidence/live_telemetry.json");
}

function getEvidenceFileUrl(file) {
  return resolveDashboardUrl(`evidence/${encodeURIComponent(file)}`);
}

function getBridgeFileUrl(file) {
  return resolveDashboardUrl(`bridge/${encodeURIComponent(file)}`);
}

let lastBridgeOnlineState = null;
let consecutiveBridgeFailures = 0;
function updateBridgeStatusPill(isOnline) {
  const livePill = document.querySelector(".live-pill");
  if (!livePill) return;
  const targetLabel = isOnline ? "LIVE SYSTEM // ONLINE" : "LIVE SYSTEM // OFFLINE";
  const hasExpectedClass = isOnline ? livePill.classList.contains("online") : livePill.classList.contains("offline");
  if (lastBridgeOnlineState === isOnline && hasExpectedClass && livePill.textContent.trim() === targetLabel) return;
  lastBridgeOnlineState = isOnline;
  livePill.classList.toggle("online", Boolean(isOnline));
  livePill.classList.toggle("offline", !isOnline);
  livePill.innerHTML = isOnline
    ? '<span class="blink-dot"></span> LIVE SYSTEM // ONLINE'
    : '<span class="blink-dot" style="background:#ff2a2a;animation:none;"></span> LIVE SYSTEM // OFFLINE';
}

function resetUnconnectedSessionState() {
  isBridgeConnected = false;
  hasLiveSessionStarted = false;
  ANOMALY_MANIFEST.length = 0;
  selectedDetectionId = null;
  currentActiveAnomaly = null;
  currentLoadedJson = null;
  currentLoadedMd = null;
  lastActiveAnomalyJson = "";
  if (evidenceViewer) {
    evidenceViewer.textContent = "Awaiting selection...";
  }
  updateBridgeStatusPill(false);
  updateOracleListIncremental();
  drawGameMap();
}

function handleBridgeFetchFailure() {
  consecutiveBridgeFailures += 1;
  if (!IS_LOCAL_HOST && isBridgeConnected && consecutiveBridgeFailures < 3) {
    return;
  }
  if (!IS_LOCAL_HOST) {
    resetUnconnectedSessionState();
  } else {
    isBridgeConnected = false;
    updateBridgeStatusPill(false);
  }
}

async function syncAnomaliesFromBridge() {
  if (!IS_LOCAL_HOST && !isBridgeConnected) {
    updateBridgeStatusPill(false);
    return false;
  }
  let res;
  try {
    res = await fetch(`http://localhost:5050/anomalies?t=${Date.now()}`, { cache: "no-store" });
  } catch (err) {
    handleBridgeFetchFailure();
    return false;
  }
  if (!res || !res.ok) {
    handleBridgeFetchFailure();
    return false;
  }
  consecutiveBridgeFailures = 0;
  isBridgeConnected = true;
  updateBridgeStatusPill(true);

  try {
    const payload = await res.json();
    const list = Array.isArray(payload)
      ? payload
      : (payload && Array.isArray(payload.anomalies) ? payload.anomalies : null);
    if (!list) return false;

    const liveIdsInBridge = new Set();
    let changed = false;
    for (const item of list) {
      const file = typeof item === "string" ? item : item?.file;
      if (!file) continue;
      const id = (typeof item === "object" && item?.id) ? item.id : file.replace(/\.json$/i, "");
      if (id.startsWith("ANOM-live-")) {
        liveIdsInBridge.add(id);
      }
      const existing = ANOMALY_MANIFEST.find(m => m.file === file || m.id === id);
      const data = await fetchJson(getEvidenceFileUrl(file));
      if (!existing) {
        const entry = { file, id };
        if (data) entry.data = data;
        ANOMALY_MANIFEST.push(entry);
        changed = true;
      } else if (data) {
        if (JSON.stringify(existing.data) !== JSON.stringify(data)) {
          existing.data = data;
          changed = true;
        }
      }
    }

    for (let i = ANOMALY_MANIFEST.length - 1; i >= 0; i--) {
      const m = ANOMALY_MANIFEST[i];
      if (m.id.startsWith("ANOM-live-") && !liveIdsInBridge.has(m.id)) {
        ANOMALY_MANIFEST.splice(i, 1);
        changed = true;
      }
    }

    const isLiveEntry = (m) =>
      m.id.startsWith("ANOM-live-") || (m.data && m.data.testRunId === "live");
    const prevOrder = ANOMALY_MANIFEST.map(m => m.id).join(",");
    ANOMALY_MANIFEST.sort((a, b) => {
      const aLive = isLiveEntry(a) ? 0 : 1;
      const bLive = isLiveEntry(b) ? 0 : 1;
      if (aLive !== bLive) return aLive - bLive;
      return 0;
    });
    if (ANOMALY_MANIFEST.map(m => m.id).join(",") !== prevOrder) {
      changed = true;
    }

    if (changed) {
      updateOracleListIncremental();
      drawGameMap();
    }
    return true;
  } catch (err) {
    console.warn("syncAnomaliesFromBridge processing error:", err);
    return false;
  }
}

async function loadAnomaly(entry, cardElement) {
  selectedDetectionId = entry.id;
  currentActiveAnomaly = entry;

  document.querySelectorAll(".oracle-card").forEach(c => {
    c.classList.toggle("active", c.getAttribute("data-anomaly-id") === entry.id || c === cardElement);
  });

  const data = entry.data || await fetchJson(getEvidenceFileUrl(entry.file));
  if (!data) {
    if (evidenceViewer) evidenceViewer.textContent = `[ERROR] Failed to fetch evidence/${entry.file}`;
    return;
  }

  entry.data = data;
  lastActiveAnomalyJson = JSON.stringify(data);
  const parsed = parsePayload(data);
  currentLoadedJson = JSON.stringify(data, null, 2);
  currentLoadedMd = "Loading Markdown report...";
  renderEvidenceContent();

  if (statRunId) statRunId.textContent = parsed.testRunId;
  if (statFaultId) statFaultId.textContent = parsed.faultID;
  if (statPos) statPos.textContent = `(${parsed.position.x.toFixed(1)}, ${parsed.position.y.toFixed(1)})`;
  if (statSev) statSev.textContent = parsed.severity;

  renderBugMarker(parsed.position.x, parsed.position.y, parsed.faultID, parsed.anomalyId);
  drawGameMap();

  const md = await fetchMarkdownReport(parsed.anomalyId);
  if (selectedDetectionId !== entry.id) return;
  currentLoadedMd = md || `Report not found: reports/BUG_${parsed.anomalyId}.md`;
  renderEvidenceContent();

  // If live stream is not already running, populate telemetryLog from data snapshots
  if (!lastStateLogContent && data.stateSnapshots && Array.isArray(data.stateSnapshots)) {
    const lines = [];
    data.stateSnapshots.forEach((snap, idx) => {
      const seq = snap.seq !== undefined ? snap.seq : idx + 1;
      const px = snap.playerX !== undefined ? Number(snap.playerX).toFixed(1) : (snap.x !== undefined ? Number(snap.x).toFixed(1) : "0.0");
      const py = snap.playerY !== undefined ? Number(snap.playerY).toFixed(1) : (snap.y !== undefined ? Number(snap.y).toFixed(1) : "0.0");

      let cmd = snap.command || snap.cmd;
      let time = snap.gameTime;

      if (!cmd && Array.isArray(data.recentActions) && data.recentActions.length > 0) {
        const matched = data.recentActions.find(a => a.seq === seq) || data.recentActions.find(a => a.seq === seq - 1) || data.recentActions[data.recentActions.length - 1];
        cmd = matched.command;
        if (time === undefined) time = matched.gameTime;
      }
      if (!cmd) cmd = "MOVE_UP";
      if (time === undefined) time = data.gameTime !== undefined ? data.gameTime : 0.0;

      lines.push(`[SEQ: ${seq}] > [STATE] Pos: (${px}, ${py}) | Cmd: ${cmd} | GameTime: ${Number(time).toFixed(1)}`);
    });

    const telemetryLog = document.getElementById("telemetryLog");
    if (telemetryLog) {
      telemetryLog.textContent = lines.join("\n");
      telemetryLog.scrollTop = telemetryLog.scrollHeight;
      const telPanel = telemetryLog.closest(".telemetry-panel");
      if (telPanel) telPanel.scrollTop = telPanel.scrollHeight;
    }
  }

  // Update Live Behavior Tree
  let latestCmd = null;
  if (data.stateSnapshots && Array.isArray(data.stateSnapshots) && data.stateSnapshots.length > 0) {
    const finalSnap = data.stateSnapshots[data.stateSnapshots.length - 1];
    latestCmd = finalSnap.command || finalSnap.cmd;
  }
  if (!latestCmd && Array.isArray(data.recentActions) && data.recentActions.length > 0) {
    latestCmd = data.recentActions[data.recentActions.length - 1].command;
  }
  if (!latestCmd) latestCmd = parsed.faultID;

  updateBehaviorTree(latestCmd, parsed.faultID);
}

function updateBehaviorTree(command, faultId) {
  const treeNodes = document.querySelectorAll(".tree-node");
  treeNodes.forEach(node => {
    node.classList.remove("active-node");
    const nameSpan = node.querySelector(".node-name");
    if (nameSpan) nameSpan.classList.remove("active-node");
  });

  const cmdUpper = (command || "").toUpperCase();
  const faultUpper = (faultId || "").toUpperCase();
  let targetNodeKey = "navigate";

  if (cmdUpper.includes("STUCK") || cmdUpper.includes("COLLISION") || faultUpper.includes("BOUNDARY")) {
    targetNodeKey = "stuck";
  } else if (
    cmdUpper.includes("INTERACT") ||
    cmdUpper.includes("PICKUP") ||
    cmdUpper.includes("TARGET") ||
    faultUpper.includes("KEY") ||
    faultUpper.includes("BUTTON") ||
    faultUpper.includes("EXIT")
  ) {
    targetNodeKey = "interact";
  } else if (cmdUpper.includes("MOVE") || cmdUpper.includes("NAV")) {
    targetNodeKey = "navigate";
  } else {
    targetNodeKey = "navigate";
  }

  const activeNode = document.querySelector(`.tree-node[data-node="${targetNodeKey}"]`);
  if (activeNode) {
    activeNode.classList.add("active-node");
    const nameSpan = activeNode.querySelector(".node-name");
    if (nameSpan) nameSpan.classList.add("active-node");
  }
}

function generateRandomHeatmap() {
  const bounds = (window.mapRenderer && levelData)
    ? window.mapRenderer.computeBounds(levelData)
    : { minX: -4.5, maxX: 33.5, minY: -13.5, maxY: 13.5 };

  const minX = bounds.minX !== undefined ? bounds.minX : -4.5;
  const maxX = bounds.maxX !== undefined ? bounds.maxX : 33.5;
  const minY = bounds.minY !== undefined ? bounds.minY : -13.5;
  const maxY = bounds.maxY !== undefined ? bounds.maxY : 13.5;

  const count = Math.floor(Math.random() * 11) + 30; // 30 to 40 cells
  const cells = [];
  for (let i = 0; i < count; i++) {
    const rx = minX + 1.0 + Math.random() * (maxX - minX - 2.0);
    const ry = minY + 1.0 + Math.random() * (maxY - minY - 2.0);
    const visits = Math.floor(Math.random() * 3) + 1; // 1 to 3 visits
    cells.push({
      cell_x: Math.round(rx * 2),
      cell_y: Math.round(ry * 2),
      world_x: Number(rx.toFixed(2)),
      world_y: Number(ry.toFixed(2)),
      visits: visits
    });
  }

  return {
    cell_size: 0.5,
    total_cells: cells.length,
    cells: cells
  };
}

function initExplorationController() {
  // 1. Agent Toggles (mutually exclusive)
  const toggles = document.querySelectorAll(".agent-toggle");
  const samplingLabel = document.getElementById("heatmapSamplingLabel");

  toggles.forEach(toggle => {
    toggle.addEventListener("click", async () => {
      toggles.forEach(t => {
        t.classList.remove("active");
        const span = t.querySelector("span");
        if (span) span.textContent = "[   ]";
      });
      toggle.classList.add("active");
      const activeSpan = toggle.querySelector("span");
      if (activeSpan) activeSpan.textContent = "[ X ]";

      const agentType = toggle.getAttribute("data-agent");

      if (agentType === "random") {
        detachHumanPlaytestListeners();
        if (samplingLabel) {
          samplingLabel.textContent = "SAMPLING: NON-DETERMINISTIC (SCATTERED)";
        }
        let data = await fetchJson(resolveDashboardUrl("evidence/heatmap_random.json"));
        if (!data || !data.cells || data.cells.length === 0) {
          data = generateRandomHeatmap();
        }
        heatmapData = data;
        window.heatmapData = heatmapData;
        drawHeatmap();
      } else if (agentType === "utility") {
        detachHumanPlaytestListeners();
        if (samplingLabel) {
          samplingLabel.textContent = "SAMPLING: UTILITY-WEIGHTED (LEVEL 01)";
        }
        const data = await fetchJson(getHeatmapUrl());
        if (data) {
          heatmapData = data;
          window.heatmapData = heatmapData;
        }
        drawHeatmap();
      } else if (agentType === "human") {
        if (samplingLabel) {
          samplingLabel.textContent = "SAMPLING: MANUAL_PLAYTEST (UNWEIGHTED)";
        }
        drawHeatmap();
      }
    });
  });

  // 2. Utility Weight Sliders
  const sliderMap = [
    { sliderId: "sliderNovelty", valId: "valNovelty" },
    { sliderId: "sliderProximity", valId: "valProximity" },
    { sliderId: "sliderVisitPenalty", valId: "valVisitPenalty" }
  ];

  let weightsSyncTimer = null;
  function syncWeightsDebounced() {
    if (weightsSyncTimer) {
      clearTimeout(weightsSyncTimer);
    }
    weightsSyncTimer = setTimeout(async () => {
      const noveltyEl = document.getElementById("sliderNovelty");
      const proximityEl = document.getElementById("sliderProximity");
      const visitPenaltyEl = document.getElementById("sliderVisitPenalty");
      if (!noveltyEl || !proximityEl || !visitPenaltyEl) return;

      const w1 = parseFloat(noveltyEl.value);
      const w2 = parseFloat(proximityEl.value);
      const w3 = parseFloat(visitPenaltyEl.value);

      try {
        const resp = await fetch("http://localhost:5050/weights", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            w1_Novelty: w1,
            w2_Proximity: w2,
            w3_VisitPenalty: w3
          })
        });
        if (!resp.ok) {
          throw new Error(`HTTP ${resp.status}`);
        }
        const res = await resp.json();
        if (res && res.status === "ok") {
          appendTelemetry(
            `[SYSTEM] Live weights synced -> Novelty: ${w1.toFixed(2)} | Proximity: ${w2.toFixed(2)} | VisitPenalty: ${w3.toFixed(2)}`
          );
        }
      } catch (err) {
        console.warn("Weights sync failed (bridge offline):", err);
      }
    }, 150);
  }

  sliderMap.forEach(({ sliderId, valId }) => {
    const slider = document.getElementById(sliderId);
    const valEl = document.getElementById(valId);
    if (slider && valEl) {
      slider.addEventListener("input", (e) => {
        valEl.textContent = parseFloat(e.target.value).toFixed(2);
        syncWeightsDebounced();
      });
    }
  });
}

function renderEvidenceContent() {
  if (!evidenceViewer) return;
  if (activeTab === "json") {
    evidenceViewer.textContent = currentLoadedJson || "No JSON payload loaded.";
  } else if (activeTab === "md") {
    evidenceViewer.textContent = currentLoadedMd || "No Markdown report loaded.";
  }
}

function setEvidenceTab(tab) {
  activeTab = tab === "md" ? "md" : "json";
  if (tabJson) tabJson.classList.toggle("active", activeTab === "json");
  if (tabMd) tabMd.classList.toggle("active", activeTab === "md");
  if (evidenceViewer) evidenceViewer.style.display = "block";
  renderEvidenceContent();
  if (activeTab === "md" && currentActiveAnomaly && (!currentLoadedMd || currentLoadedMd.startsWith("Report not found") || currentLoadedMd === "Loading Markdown report...")) {
    const anomalyId = (currentActiveAnomaly.data && currentActiveAnomaly.data.anomalyId) || currentActiveAnomaly.id;
    if (anomalyId) {
      fetchMarkdownReport(anomalyId).then((md) => {
        if (activeTab === "md" && selectedDetectionId === currentActiveAnomaly.id) {
          currentLoadedMd = md || `Report not found: reports/BUG_${anomalyId}.md`;
          renderEvidenceContent();
        }
      });
    }
  }
}

let wasdKeydownHandler = null;
let wasdKeyupHandler = null;
let lastWasdKeydownAt = 0;
let pendingWasdStopTimer = null;

function detachHumanPlaytestListeners() {
  if (pendingWasdStopTimer) {
    clearTimeout(pendingWasdStopTimer);
    pendingWasdStopTimer = null;
  }
  if (wasdKeydownHandler) {
    window.removeEventListener("keydown", wasdKeydownHandler);
    wasdKeydownHandler = null;
  }
  if (wasdKeyupHandler) {
    window.removeEventListener("keyup", wasdKeyupHandler);
    wasdKeyupHandler = null;
  }
}

function appendTelemetry(text) {
  const telemetryLog = document.getElementById("telemetryLog");
  if (telemetryLog) {
    if (telemetryLog.textContent && telemetryLog.textContent.trim().length > 0) {
      telemetryLog.textContent += "\n" + text;
    } else {
      telemetryLog.textContent = text;
    }
    telemetryLog.scrollTop = telemetryLog.scrollHeight;
    const telPanel = telemetryLog.closest(".telemetry-panel");
    if (telPanel) telPanel.scrollTop = telPanel.scrollHeight;
  }
}

function initPathBetaControl() {
  const btnPath = document.getElementById("btnPath");
  const pathMenu = document.getElementById("pathMenu");
  const pathMenuWrap = document.getElementById("pathMenuWrap");
  const currentPathLabel = document.getElementById("currentProjectPathLabel");
  const btnAddPath = document.getElementById("btnAddProjectPath");
  const btnUpdatePath = document.getElementById("btnUpdateProjectPath");
  const pathInputForm = document.getElementById("pathInputForm");
  const projectPathInput = document.getElementById("projectPathInput");
  const btnPathConfirm = document.getElementById("btnPathConfirm");
  const btnPathCancel = document.getElementById("btnPathCancel");
  const sceneMetaValue = document.getElementById("sceneMetaValue");
  if (!btnPath || !pathMenu) return;

  const DEFAULT_PATH = "My project (Level_01.unity)";
  const params = new URLSearchParams(window.location.search);
  const queryProject = (params.get("project") || "").trim();
  let savedActive = "";
  try {
    savedActive = (localStorage.getItem("testbit_active_project_path") || "").trim();
  } catch (err) {
    savedActive = "";
  }
  let activeProjectPath = queryProject || savedActive || DEFAULT_PATH;
  let pathActionMode = "add";

  function extractFolderName(pathStr) {
    const cleaned = String(pathStr || "").trim().replace(/[\\/]+$/, "");
    if (!cleaned) return "Project";
    const parts = cleaned.split(/[\\/]/).filter(Boolean);
    return parts.length > 0 ? parts[parts.length - 1] : cleaned;
  }

  function applyProjectDisplay(pathStr, isCustom) {
    if (currentPathLabel) currentPathLabel.textContent = pathStr;
    if (isCustom && pathStr !== DEFAULT_PATH) {
      const folderName = extractFolderName(pathStr);
      document.title = `TEST_BIT Automator — ${folderName} [beta]`;
      if (sceneMetaValue) sceneMetaValue.textContent = `${folderName} (beta)`;
    } else if (sceneMetaValue) {
      sceneMetaValue.textContent = "Level_01.unity";
    }
  }

  function closePathMenu() {
    pathMenu.style.display = "none";
    if (pathInputForm) pathInputForm.style.display = "none";
  }

  applyProjectDisplay(activeProjectPath, Boolean(queryProject || savedActive));
  if (queryProject) {
    appendTelemetry(`[PATH_BETA] Loaded demo project tab: ${queryProject}`);
  }

  btnPath.addEventListener("click", (evt) => {
    evt.stopPropagation();
    const isOpen = pathMenu.style.display === "flex";
    if (isOpen) {
      closePathMenu();
    } else {
      pathMenu.style.display = "flex";
    }
  });

  document.addEventListener("click", (evt) => {
    if (pathMenuWrap && !pathMenuWrap.contains(evt.target)) {
      closePathMenu();
    }
  });

  document.addEventListener("keydown", (evt) => {
    if (evt.key === "Escape") closePathMenu();
  });

  if (btnAddPath) {
    btnAddPath.addEventListener("click", () => {
      pathActionMode = "add";
      if (pathInputForm) pathInputForm.style.display = "flex";
      if (projectPathInput) {
        projectPathInput.value = "";
        projectPathInput.placeholder = "C:\\Path\\To\\Your2DUnityGame";
        projectPathInput.focus();
      }
    });
  }

  if (btnUpdatePath) {
    btnUpdatePath.addEventListener("click", () => {
      pathActionMode = "update";
      if (pathInputForm) pathInputForm.style.display = "flex";
      if (projectPathInput) {
        projectPathInput.value = activeProjectPath;
        projectPathInput.focus();
        projectPathInput.select();
      }
    });
  }

  if (btnPathCancel) {
    btnPathCancel.addEventListener("click", () => {
      if (pathInputForm) pathInputForm.style.display = "none";
    });
  }

  const submitPathForm = () => {
    const val = projectPathInput ? projectPathInput.value.trim() : "";
    if (!val) return;
    if (pathActionMode === "add") {
      try {
        const existing = JSON.parse(localStorage.getItem("testbit_saved_project_paths") || "[]");
        const list = Array.isArray(existing) ? existing : [];
        if (!list.includes(val)) list.push(val);
        localStorage.setItem("testbit_saved_project_paths", JSON.stringify(list));
      } catch (err) {
        // ignore storage errors
      }
      appendTelemetry(`[PATH_BETA] Opening new tab for project: ${val}`);
      closePathMenu();
      window.open("dashboard.html?project=" + encodeURIComponent(val), "_blank");
    } else {
      activeProjectPath = val;
      try {
        localStorage.setItem("testbit_active_project_path", val);
      } catch (err) {
        // ignore storage errors
      }
      try {
        const url = new URL(window.location.href);
        url.searchParams.set("project", val);
        window.history.replaceState({}, "", url.toString());
      } catch (err) {
        // ignore history errors
      }
      applyProjectDisplay(val, true);
      closePathMenu();
      appendTelemetry(`[PATH_BETA] Updated active project path: ${val}`);
    }
  };

  if (btnPathConfirm) {
    btnPathConfirm.addEventListener("click", submitPathForm);
  }
  if (projectPathInput) {
    projectPathInput.addEventListener("keydown", (evt) => {
      if (evt.key === "Enter") {
        evt.preventDefault();
        submitPathForm();
      }
    });
  }
}

function initTopbarActions() {
  initPathBetaControl();
  const btnBridge = document.getElementById("btnBridge");
  const btnPlay = document.getElementById("btnPlay");
  const btnPause = document.getElementById("btnPause");
  const btnRec = document.getElementById("btnRec");

  if (btnBridge) {
    btnBridge.addEventListener("click", async () => {
      const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
      const timer = controller ? setTimeout(() => controller.abort(), 2000) : null;
      let online = false;
      try {
        const res = await fetch(
          `http://localhost:5050/anomalies?t=${Date.now()}`,
          controller ? { signal: controller.signal, cache: "no-store" } : { cache: "no-store" }
        );
        online = res.ok;
      } catch (err) {
        online = false;
      } finally {
        if (timer) clearTimeout(timer);
      }

      if (online) {
        consecutiveBridgeFailures = 0;
        isBridgeConnected = true;
        hasLiveSessionStarted = true;
        updateBridgeStatusPill(true);
        btnBridge.classList.add("active");
        btnBridge.title = "Bridge online (localhost:5050)";
        await init();
        await pollLiveUpdates();
        await pollLiveTelemetry();
        updateBridgeStatusPill(isBridgeConnected);
        appendTelemetry("[BRIDGE] Online (localhost:5050) — anomalies & telemetry synced.");
      } else {
        consecutiveBridgeFailures = 0;
        if (!IS_LOCAL_HOST) {
          resetUnconnectedSessionState();
        } else {
          isBridgeConnected = false;
          updateBridgeStatusPill(false);
        }
        btnBridge.classList.remove("active");
        const cmd = "python python/local_bridge.py";
        btnBridge.title = `Bridge offline — run: ${cmd}`;
        let copied = false;
        try {
          if (navigator.clipboard && navigator.clipboard.writeText) {
            await navigator.clipboard.writeText(cmd);
            copied = true;
          }
        } catch (err) {
          copied = false;
        }
        appendTelemetry(
          copied
            ? `[BRIDGE] Offline — run: ${cmd} (copied to clipboard)`
            : `[BRIDGE] Offline — please run: ${cmd}`
        );
      }
    });
  }

  const WASD_COMMANDS = {
    KeyW: "MOVE_UP",
    KeyS: "MOVE_DOWN",
    KeyA: "MOVE_LEFT",
    KeyD: "MOVE_RIGHT",
    w: "MOVE_UP",
    s: "MOVE_DOWN",
    a: "MOVE_LEFT",
    d: "MOVE_RIGHT",
    W: "MOVE_UP",
    S: "MOVE_DOWN",
    A: "MOVE_LEFT",
    D: "MOVE_RIGHT"
  };

  if (btnPlay) {
    btnPlay.addEventListener("click", async () => {
      isTelemetryPaused = false;
      hasLiveSessionStarted = true;
      selectedDetectionId = null;
      currentActiveAnomaly = null;
      restoreDefaultAnomalyManifest();
      updateOracleListIncremental();
      liveTrail = [];
      livePlayerPos = null;
      lastLiveTelemetryText = "";
      lastHeatmapJson = "";
      lastLiveHeatmapText = "";
      document.querySelectorAll(".oracle-card").forEach(c => c.classList.remove("active"));
      drawGameMap();
      const activeToggle = document.querySelector(".agent-toggle.active");
      const agentType = activeToggle ? activeToggle.getAttribute("data-agent") : "utility";

      if (agentType === "utility") {
        detachHumanPlaytestListeners();
        appendTelemetry("[SYSTEM] Initiating run_utility_agent.py...");
        try {
          const resp = await fetch("http://localhost:5050/run", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ script: "run_utility_agent.py" })
          });
          const res = await resp.json();
          if (res.status === "ok") {
            appendTelemetry(`[SYSTEM] Started run_utility_agent.py (PID: ${res.pid})`);
          } else {
            appendTelemetry(`[SYSTEM] Error launching agent: ${res.message}`);
          }
        } catch (err) {
          appendTelemetry(`[SYSTEM] Bridge connection failed (port 5050 offline): ${err.message}`);
        }
      } else if (agentType === "random") {
        detachHumanPlaytestListeners();
        appendTelemetry("[SYSTEM] Initiating random_tester.py...");
        try {
          const resp = await fetch("http://localhost:5050/run", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ script: "random_tester.py" })
          });
          const res = await resp.json();
          if (res.status === "ok") {
            appendTelemetry(`[SYSTEM] Started random_tester.py (PID: ${res.pid})`);
          } else {
            appendTelemetry(`[SYSTEM] Error launching agent: ${res.message}`);
          }
        } catch (err) {
          appendTelemetry(`[SYSTEM] Bridge connection failed (port 5050 offline): ${err.message}`);
        }
      } else if (agentType === "human") {
        try {
          await fetch("http://localhost:5050/stop", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({})
          });
          await fetch("http://localhost:5050/wasd", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ command: "MANUAL" })
          });
        } catch (err) {
          console.warn("Bridge stop/manual setup before human playtest failed:", err);
        }
        appendTelemetry("[SYSTEM] Human Playtest (WASD) mode engaged. Press W, A, S, D to navigate.");

        detachHumanPlaytestListeners();
        const sendWasdStop = async () => {
          try {
            await fetch("http://localhost:5050/wasd", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ command: "STOP" })
            });
          } catch (err) {
            console.warn("WASD keyup STOP dispatch error:", err);
          }
        };

        wasdKeydownHandler = async (evt) => {
          if (evt.repeat) return;
          const key = evt.code || evt.key;
          const cmd = WASD_COMMANDS[key] || WASD_COMMANDS[evt.key];
          if (cmd) {
            evt.preventDefault();
            if (pendingWasdStopTimer) {
              clearTimeout(pendingWasdStopTimer);
              pendingWasdStopTimer = null;
            }
            lastWasdKeydownAt = Date.now();
            appendTelemetry(`[MANUAL_INPUT] Key '${evt.key.toUpperCase()}' -> Sending ${cmd}`);
            try {
              await fetch("http://localhost:5050/wasd", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ command: cmd })
              });
            } catch (err) {
              console.warn("WASD bridge dispatch error:", err);
            }
          }
        };
        wasdKeyupHandler = async (evt) => {
          const key = evt.code || evt.key;
          const cmd = WASD_COMMANDS[key] || WASD_COMMANDS[evt.key];
          if (cmd) {
            evt.preventDefault();
            const elapsed = Date.now() - lastWasdKeydownAt;
            const remaining = Math.max(0, 150 - elapsed);
            if (pendingWasdStopTimer) {
              clearTimeout(pendingWasdStopTimer);
              pendingWasdStopTimer = null;
            }
            if (remaining > 0) {
              pendingWasdStopTimer = setTimeout(() => {
                pendingWasdStopTimer = null;
                sendWasdStop();
              }, remaining);
            } else {
              await sendWasdStop();
            }
          }
        };
        window.addEventListener("keydown", wasdKeydownHandler);
        window.addEventListener("keyup", wasdKeyupHandler);
      }
    });
  }

  if (btnPause) {
    btnPause.addEventListener("click", async () => {
      isTelemetryPaused = true;
      detachHumanPlaytestListeners();
      appendTelemetry("[SYSTEM] Pause requested. Stopping agent via bridge...");
      try {
        const resp = await fetch("http://localhost:5050/stop", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({})
        });
        if (!resp.ok) {
          throw new Error(`HTTP ${resp.status}`);
        }
        const res = await resp.json();
        appendTelemetry(`[SYSTEM] ${res.message || "Agent stopped"}. Unity command: STOP`);
        await syncAnomaliesFromBridge();
      } catch (err) {
        appendTelemetry(`[SYSTEM] Bridge offline or error stopping agent: ${err.message}`);
      }
    });
  }

  if (btnRec) {
    btnRec.addEventListener("click", () => {
      appendTelemetry("[SYSTEM] REC activated. Live telemetry frames recorded to buffer.");
    });
  }
}

function updateOracleListIncremental() {
  if (!oracleList) return;

  if (oracleCount && oracleCount.textContent !== `${ANOMALY_MANIFEST.length} DETECTIONS`) {
    oracleCount.textContent = `${ANOMALY_MANIFEST.length} DETECTIONS`;
  }

  if (ANOMALY_MANIFEST.length === 0) {
    oracleList.querySelectorAll(".oracle-card").forEach(el => el.remove());
    if (!oracleList.querySelector(".oracle-empty-placeholder")) {
      const emptyEl = document.createElement("div");
      emptyEl.className = "oracle-empty-placeholder";
      emptyEl.style.padding = "10px";
      emptyEl.style.color = "var(--fg-dim)";
      emptyEl.style.fontSize = "11px";
      emptyEl.textContent = "Awaiting [ BRIDGE ] or [ PLAY ] to load detections.";
      oracleList.appendChild(emptyEl);
    }
    return;
  }

  const placeholder = oracleList.querySelector(".oracle-empty-placeholder");
  if (placeholder) placeholder.remove();

  const activeIds = new Set(ANOMALY_MANIFEST.map(m => m.id));
  oracleList.querySelectorAll(".oracle-card").forEach(el => {
    const id = el.getAttribute("data-anomaly-id");
    if (id && !activeIds.has(id)) {
      el.remove();
    }
  });

  for (let i = 0; i < ANOMALY_MANIFEST.length; i++) {
    const entry = ANOMALY_MANIFEST[i];
    let card = oracleList.querySelector(`.oracle-card[data-anomaly-id="${entry.id}"]`);
    const isSelected = selectedDetectionId ? (entry.id === selectedDetectionId) : (i === 0);

    if (!card) {
      card = document.createElement("div");
      card.className = "oracle-card fade-in";
      card.setAttribute("data-anomaly-id", entry.id);
      card.onclick = () => {
        if (selectedDetectionId === entry.id) {
          selectedDetectionId = null;
          currentActiveAnomaly = null;
          card.classList.remove("active");
          const telemetryLog = document.getElementById("telemetryLog");
          if (telemetryLog) {
            telemetryLog.textContent = "[SYSTEM] Switched to LIVE SYSTEM mode.\n";
          }
          drawGameMap();
        } else {
          selectedDetectionId = entry.id;
          loadAnomaly(entry, card);
        }
      };
    }
    const currentAtIdx = oracleList.children[i] || null;
    if (currentAtIdx !== card) {
      oracleList.insertBefore(card, currentAtIdx);
    }

    card.classList.toggle("active", isSelected);

    if (entry.data) {
      const parsed = parsePayload(entry.data);
      const richKey = `${parsed.faultID}|${parsed.severity}|${parsed.position.x.toFixed(1)},${parsed.position.y.toFixed(1)}|${parsed.testRunId}`;
      if (card.getAttribute("data-render-key") !== richKey) {
        card.setAttribute("data-render-key", richKey);
        card.innerHTML = `
          <div class="oracle-title">
            <span>${parsed.faultID}</span>
            <span style="color:#ff2a2a">${parsed.severity}</span>
          </div>
          <div class="oracle-meta">
            <span>Pos: (${parsed.position.x.toFixed(1)}, ${parsed.position.y.toFixed(1)})</span> | 
            <span>Run: ${parsed.testRunId}</span>
          </div>
        `;
      }
    } else {
      if (!card.querySelector(".oracle-title")) {
        card.innerHTML = `
          <div class="oracle-title"><span>${entry.id}</span></div>
          <div class="oracle-meta">File: evidence/${entry.file}</div>
        `;
      }
    }
  }
}

const MAX_LIVE_TRAIL_POINTS = 600;
let liveTrailSource = null;

function pushLiveTrailPoint(numX, numY) {
  if (!Number.isFinite(numX) || !Number.isFinite(numY)) return false;
  if (livePlayerPos && livePlayerPos.x === numX && livePlayerPos.y === numY) return false;
  livePlayerPos = { x: numX, y: numY };
  liveTrail.push({ x: numX, y: numY });
  if (liveTrail.length > MAX_LIVE_TRAIL_POINTS) {
    liveTrail.splice(0, liveTrail.length - MAX_LIVE_TRAIL_POINTS);
  }
  return true;
}

function updateLiveTelemetryFromLog(logText, prevLineCount = 0) {
  const telemetryLog = document.getElementById("telemetryLog");
  if (!telemetryLog) return;

  const rawLines = logText.trim().split("\n").filter(Boolean);
  if (rawLines.length === 0) return;

  const recentStart = Math.max(0, rawLines.length - 120);
  const recentLines = rawLines.slice(recentStart);
  const formattedLines = [];
  let latestCmd = null;
  let hasNewCoords = false;
  const canUpdateTrail = liveTrailSource !== "telemetry";
  if (canUpdateTrail) {
    liveTrailSource = "statelog";
  }
  const latestFaultId = currentActiveAnomaly ? (currentActiveAnomaly.data?.ruleId || currentActiveAnomaly.data?.anomalyId) : null;

  for (let i = 0; i < recentLines.length; i++) {
    try {
      const snap = JSON.parse(recentLines[i]);
      const globalIdx = recentStart + i;
      const seq = snap.seq !== undefined ? snap.seq : (globalIdx + 1);
      const numX = snap.playerX !== undefined ? Number(snap.playerX) : (snap.x !== undefined ? Number(snap.x) : NaN);
      const numY = snap.playerY !== undefined ? Number(snap.playerY) : (snap.y !== undefined ? Number(snap.y) : NaN);
      const px = Number.isFinite(numX) ? numX.toFixed(1) : "0.0";
      const py = Number.isFinite(numY) ? numY.toFixed(1) : "0.0";
      if (canUpdateTrail && globalIdx >= prevLineCount) {
        if (pushLiveTrailPoint(numX, numY)) {
          hasNewCoords = true;
        }
      }
      const cmd = snap.command || snap.cmd || "MOVE_UP";
      const time = snap.gameTime !== undefined ? snap.gameTime : (snap.timestamp !== undefined ? snap.timestamp : 0.0);

      formattedLines.push(`[SEQ: ${seq}] > [STATE] Pos: (${px}, ${py}) | Cmd: ${cmd} | GameTime: ${Number(time).toFixed(1)}`);
      latestCmd = cmd;
    } catch (e) {
      // ignore
    }
  }

  if (formattedLines.length > 0) {
    const newText = formattedLines.join("\n");
    if (telemetryLog.textContent !== newText) {
      telemetryLog.textContent = newText;
      telemetryLog.scrollTop = telemetryLog.scrollHeight;
      const telPanel = telemetryLog.closest(".telemetry-panel");
      if (telPanel) telPanel.scrollTop = telPanel.scrollHeight;
    }
  }

  if (hasNewCoords) {
    drawGameMap();
  }

  if (latestCmd) {
    updateBehaviorTree(latestCmd, latestFaultId);
  }
}

let isPolling = false;
async function pollLiveUpdates() {
  if (isTelemetryPaused || isPolling) return;
  isPolling = true;

  try {
    // 1. Poll Heatmap (evidence/heatmap_latest.json)
    if (hasLiveSessionStarted || isBridgeConnected) {
      try {
        const heatmapRes = await fetch(getHeatmapUrl(), { cache: "no-store" });
        if (isTelemetryPaused) return;
        if (heatmapRes.ok) {
          const heatmapText = await heatmapRes.text();
          if (isTelemetryPaused) return;
          if (heatmapText && heatmapText !== lastHeatmapJson) {
            const parsed = JSON.parse(heatmapText);
            if (parsed && Array.isArray(parsed.cells)) {
              lastHeatmapJson = heatmapText;
              lastLiveHeatmapText = heatmapText;
              heatmapData = parsed;
              window.heatmapData = heatmapData;
              drawHeatmap();
            }
          }
        }
      } catch (err) {
        // silent fetch error during write
      }
    }

    // 2. Poll Live Telemetry (bridge/game_state_log.jsonl)
    if ((hasLiveSessionStarted || isBridgeConnected) && (IS_LOCAL_HOST || isBridgeConnected)) {
      try {
        const stateLogRes = await fetch(getBridgeFileUrl("game_state_log.jsonl"), { cache: "no-store" });
        if (isTelemetryPaused) return;
        if (stateLogRes.ok) {
          const stateLogText = await stateLogRes.text();
          if (isTelemetryPaused) return;
          if (!stateLogText || stateLogText.trim().length === 0) {
            if (lastStateLogContent !== "") {
              lastStateLogContent = "";
              if (liveTrailSource === "statelog") {
                liveTrailSource = null;
                liveTrail = [];
                livePlayerPos = null;
                drawGameMap();
              }
            }
          } else if (stateLogText !== lastStateLogContent) {
            const oldLines = lastStateLogContent ? lastStateLogContent.trim().split("\n").filter(Boolean) : [];
            const newLines = stateLogText.trim().split("\n").filter(Boolean);
            const isTruncated = newLines.length < oldLines.length || stateLogText.length < lastStateLogContent.length;
            if (isTruncated && liveTrailSource === "statelog") {
              liveTrail = [];
              livePlayerPos = null;
            }
            const prevLineCount = isTruncated ? 0 : oldLines.length;
            lastStateLogContent = stateLogText;
            updateLiveTelemetryFromLog(stateLogText, prevLineCount);
          }
        }
      } catch (err) {
        // silent
      }
    }

    // 3. Poll Active Anomaly Data if file changed
    if (currentActiveAnomaly && currentActiveAnomaly.file) {
      try {
        const anomRes = await fetch(getEvidenceFileUrl(currentActiveAnomaly.file), { cache: "no-store" });
        if (anomRes.ok) {
          const anomText = await anomRes.text();
          if (anomText !== lastActiveAnomalyJson) {
            lastActiveAnomalyJson = anomText;
            const data = JSON.parse(anomText);
            currentActiveAnomaly.data = data;
            const parsed = parsePayload(data);
            currentLoadedJson = JSON.stringify(data, null, 2);

            if (statRunId) statRunId.textContent = parsed.testRunId;
            if (statFaultId) statFaultId.textContent = parsed.faultID;
            if (statPos) statPos.textContent = `(${parsed.position.x.toFixed(1)}, ${parsed.position.y.toFixed(1)})`;
            if (statSev) statSev.textContent = parsed.severity;

            renderBugMarker(parsed.position.x, parsed.position.y, parsed.faultID, parsed.anomalyId);
            drawGameMap();

            if (activeTab === "json" && evidenceViewer) {
              evidenceViewer.textContent = currentLoadedJson;
            }
          }
        }
      } catch (err) {
        // silent
      }
    }

    // 4. Discover new anomalies from bridge & update Oracle list incrementally
    if (hasLiveSessionStarted || isBridgeConnected) {
      await syncAnomaliesFromBridge();
      updateOracleListIncremental();
    }

  } catch (e) {
    console.warn("Polling error:", e);
  } finally {
    isPolling = false;
  }
}

let isTelemetryPaused = false;
let lastLiveTelemetryText = "";
let lastLiveHeatmapText = "";
let isPollingLiveTelemetry = false;
let liveTelemetryInterval = null;

async function pollLiveTelemetry() {
  if (isTelemetryPaused || (!hasLiveSessionStarted && !isBridgeConnected)) return;
  if (isPollingLiveTelemetry) return;
  isPollingLiveTelemetry = true;

  try {
    // 1. Fetch evidence/heatmap_latest.json and update the green grid in real-time
    try {
      const hmRes = await fetch(getHeatmapUrl(), { cache: "no-store" });
      if (isTelemetryPaused) return;
      if (hmRes.ok) {
        const hmText = await hmRes.text();
        if (isTelemetryPaused) return;
        if (hmText && hmText !== lastLiveHeatmapText) {
          const parsed = JSON.parse(hmText);
          if (parsed && Array.isArray(parsed.cells)) {
            lastLiveHeatmapText = hmText;
            lastHeatmapJson = hmText;
            heatmapData = parsed;
            window.heatmapData = heatmapData;
            drawHeatmap();
          }
        }
      }
    } catch (e) {
      // silent
    }

    // 2. Fetch evidence/live_telemetry.json and append new lines to #telemetryLog
    try {
      const telRes = await fetch(getTelemetryUrl(), { cache: "no-store" });
      if (isTelemetryPaused) return;
      if (telRes.ok) {
        const telText = await telRes.text();
        if (isTelemetryPaused) return;
        if (!telText || telText.trim().length === 0) {
          if (lastLiveTelemetryText !== "") {
            lastLiveTelemetryText = "";
            if (liveTrailSource === "telemetry") {
              liveTrailSource = null;
              liveTrail = [];
              livePlayerPos = null;
              drawGameMap();
            }
          }
        } else if (telText !== lastLiveTelemetryText) {
          const oldLines = lastLiveTelemetryText ? lastLiveTelemetryText.trim().split("\n").filter(Boolean) : [];
          const allLines = telText.trim().split("\n").filter(Boolean);
          const truncated = allLines.length < oldLines.length || telText.length < lastLiveTelemetryText.length;
          const switchingFromStatelog = liveTrailSource === "statelog";
          if (truncated || switchingFromStatelog) {
            liveTrail = [];
            livePlayerPos = null;
          }
          liveTrailSource = "telemetry";
          const newLines = (truncated || switchingFromStatelog) ? allLines : allLines.slice(oldLines.length);
          lastLiveTelemetryText = telText;

          if (newLines.length > 0) {
            const telemetryLog = document.getElementById("telemetryLog");
            if (telemetryLog) {
              const formattedNew = [];
              let hasNewCoords = false;
              for (const line of newLines) {
                if (!line.trim()) continue;
                try {
                  const snap = JSON.parse(line);
                  const seq = snap.seq !== undefined ? snap.seq : "?";
                  const numX = snap.playerX !== undefined ? Number(snap.playerX) : (snap.x !== undefined ? Number(snap.x) : NaN);
                  const numY = snap.playerY !== undefined ? Number(snap.playerY) : (snap.y !== undefined ? Number(snap.y) : NaN);
                  const px = Number.isFinite(numX) ? numX.toFixed(1) : "0.0";
                  const py = Number.isFinite(numY) ? numY.toFixed(1) : "0.0";
                  if (pushLiveTrailPoint(numX, numY)) {
                    hasNewCoords = true;
                  }
                  const cmd = snap.command || snap.cmd || "MOVE_UP";
                  const time = snap.gameTime !== undefined ? Number(snap.gameTime).toFixed(1) : "0.0";
                  let rulesStr = "";
                  if (snap.ruleChecks) {
                    const r = snap.ruleChecks;
                    rulesStr = ` | Rules: [Key:${r.hasKey ? 'Y' : 'N'} B1:${r.button1Pressed ? 'Y' : 'N'} B2:${r.button2Pressed ? 'Y' : 'N'} Exit:${r.exitUnlocked ? 'Y' : 'N'}]`;
                  }
                  formattedNew.push(`[SEQ: ${seq}] > [STATE] Pos: (${px}, ${py}) | Cmd: ${cmd} | GameTime: ${time}${rulesStr}`);
                  updateBehaviorTree(cmd, null);
                } catch (e) {
                  formattedNew.push(line);
                }
              }

              if (formattedNew.length > 0) {
                const appendChunk = formattedNew.join("\n");
                if (telemetryLog.textContent && telemetryLog.textContent.trim().length > 0) {
                  telemetryLog.textContent += "\n" + appendChunk;
                } else {
                  telemetryLog.textContent = appendChunk;
                }
                telemetryLog.scrollTop = telemetryLog.scrollHeight;
                const telPanel = telemetryLog.closest(".telemetry-panel");
                if (telPanel) telPanel.scrollTop = telPanel.scrollHeight;
              }
              if (hasNewCoords) {
                drawGameMap();
              }
            }
          }
        }
      }
    } catch (e) {
      // silent
    }
  } catch (err) {
    console.warn("pollLiveTelemetry error:", err);
  } finally {
    isPollingLiveTelemetry = false;
  }
}

// =============================================================================
// Initialization Pipeline
// =============================================================================
let listenersInitialized = false;
async function init() {
  const bounds = await fetchJson(resolveDashboardUrl("evidence/map_bounds.json"));
  if (bounds && bounds.minX !== undefined && bounds.maxX !== undefined) {
    mapBounds = bounds;
  }

  const tempImage = new Image();
  tempImage.src = resolveDashboardUrl("evidence/level_map_render.png");
  tempImage.onload = () => {
    // ONLY swap the image and trigger a redraw AFTER the download is fully complete
    mapImage = tempImage;
    mapImageLoaded = true;
    drawGameMap();
    drawHeatmap();
  };

  if (hasLiveSessionStarted || isBridgeConnected) {
    heatmapData = await fetchJson(getHeatmapUrl());
    if (heatmapData) {
      lastHeatmapJson = JSON.stringify(heatmapData);
    }
  } else {
    livePlayerPos = null;
    liveTrail = [];
    liveTrailSource = null;
    lastHeatmapJson = "";
    lastLiveHeatmapText = "";
    lastLiveTelemetryText = "";
    heatmapData = { cell_size: 0.5, total_cells: 0, cells: [] };
    const telemetryLog = document.getElementById("telemetryLog");
    if (telemetryLog) {
      telemetryLog.textContent = "[SYSTEM] Awaiting [ BRIDGE ] or [ PLAY ] to start live telemetry.\n";
    }
  }
  levelData = await fetchJson(resolveDashboardUrl("evidence/level_data.json"));
  window.heatmapData = heatmapData;
  window.levelData = levelData;

  drawGameMap();
  drawHeatmap();

  if (oracleList) {
    if (hasLiveSessionStarted || isBridgeConnected) {
      restoreDefaultAnomalyManifest();
      await syncAnomaliesFromBridge();
      for (let i = ANOMALY_MANIFEST.length - 1; i >= 0; i--) {
        const entry = ANOMALY_MANIFEST[i];
        if (!entry.data) {
          const data = await fetchJson(getEvidenceFileUrl(entry.file));
          if (data) {
            entry.data = data;
          } else {
            ANOMALY_MANIFEST.splice(i, 1);
          }
        }
      }
      drawGameMap();
    }

    updateOracleListIncremental();

    if (ANOMALY_MANIFEST.length > 0 && selectedDetectionId) {
      const targetEntry = ANOMALY_MANIFEST.find(m => m.id === selectedDetectionId) || ANOMALY_MANIFEST[0];
      const targetCard = oracleList.querySelector(`.oracle-card[data-anomaly-id="${targetEntry.id}"]`);
      loadAnomaly(targetEntry, targetCard);
    }
  }

  if (!listenersInitialized) {
    listenersInitialized = true;
    const livePill = document.querySelector(".live-pill");
    if (livePill) {
      livePill.style.cursor = "pointer";
      livePill.title = "Click to toggle LIVE SYSTEM monitoring";
      livePill.addEventListener("click", () => {
        selectedDetectionId = null;
        currentActiveAnomaly = null;
        document.querySelectorAll(".oracle-card").forEach(c => c.classList.remove("active"));
        const telemetryLog = document.getElementById("telemetryLog");
        if (telemetryLog) {
          telemetryLog.textContent = "[SYSTEM] LIVE SYSTEM monitoring active.\n";
        }
        drawGameMap();
      });
    }

    initExplorationController();
    initTopbarActions();
  }

  // Start incremental live polling
  if (!pollingInterval) {
    pollingInterval = setInterval(pollLiveUpdates, 500);
  }

  // Start real-time live telemetry poller for LIVE SYSTEM mode
  if (!liveTelemetryInterval) {
    liveTelemetryInterval = setInterval(pollLiveTelemetry, 500);
  }
}

function refreshAll() {
  init();
}

function resetProjection() {
  drawGameMap();
  drawHeatmap();
}

window.addEventListener("resize", () => {
  drawGameMap();
  drawHeatmap();
});

if (gameMapCanvas) {
  gameMapCanvas.addEventListener("click", (evt) => {
    if (!window.mapRenderer || !levelData) return;
    const rect = gameMapCanvas.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    const clickX = (evt.clientX - rect.left) * dpr;
    const clickY = (evt.clientY - rect.top) * dpr;

    const bounds = window.mapRenderer.computeBounds(levelData);
    const transform = window.mapRenderer.makeTransform(gameMapCanvas, bounds, 24 * dpr);
    const worldPos = transform.toWorld(clickX, clickY);

    const faults = getAllFaults();
    for (let i = 0; i < faults.length; i++) {
      const f = faults[i];
      const dx = f.position.x - worldPos.x;
      const dy = f.position.y - worldPos.y;
      const dist = Math.sqrt(dx * dx + dy * dy);
      if (dist < 1.5) {
        const entry = ANOMALY_MANIFEST.find(m => m.id === f.id);
        if (entry) {
          const cards = Array.from(document.querySelectorAll(".oracle-card"));
          const card = cards.find(c => c.innerText.includes(f.faultID));
          loadAnomaly(entry, card);
          break;
        }
      }
    }
  });
}

window.addEventListener("DOMContentLoaded", init);
