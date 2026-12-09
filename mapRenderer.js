/**
 * mapRenderer.js
 * Crisp canvas renderer for Unity level geometry and fault markers.
 */
(function (global) {
  "use strict";

  // Exact sampled color palette from Unity
  const COLORS = {
    background: "#314d79",     // Unity Camera flat blue
    wall: "#ffffff",           // Solid white walls
    startRoomWall: "#cd892e",  // Amber start room walls (WALL_01, WALL_03, WALL_04)
    key: "#e47044",            // KEY_01 - Solid coral/orange square
    button1: "#b073f3",        // B1 - Solid lavender/purple square
    button2: "#27b8e2",        // B2 - Solid cyan square
    exit: "#54ea23",           // EXIT_01 - Solid green square/region
    door: "#1e78c1",           // EXIT_DOOR - Solid deep-blue rectangle
    player: "#ffffff",         // PLAYER_01 - Solid white dot
    faultRing: "#ff2a2a",      // Fault ring
    faultRingSelected: "#ff2a2a"
  };

  /**
   * Computes the bounding box of the level geometry.
   */
  function computeBounds(level) {
    const elements = Array.isArray(level) ? level : (level && level.elements) || [];
    if (elements.length === 0) {
      return { minX: -4.5, maxX: 33.5, minY: -13.5, maxY: 13.5, width: 38, height: 27 };
    }

    let minX = Infinity;
    let maxX = -Infinity;
    let minY = Infinity;
    let maxY = -Infinity;

    for (let i = 0; i < elements.length; i++) {
      const e = elements[i];
      if (!e || e.width === undefined || e.height === undefined) continue;
      const hw = (Number(e.width) || 0) / 2;
      const hh = (Number(e.height) || 0) / 2;
      const x = Number(e.x) || 0;
      const y = Number(e.y) || 0;

      if (x - hw < minX) minX = x - hw;
      if (x + hw > maxX) maxX = x + hw;
      if (y - hh < minY) minY = y - hh;
      if (y + hh > maxY) maxY = y + hh;
    }

    const width = Math.max(maxX - minX, 0.001);
    const height = Math.max(maxY - minY, 0.001);

    return { minX, maxX, minY, maxY, width, height };
  }

  /**
   * Creates a transform that fits the level geometry into the canvas,
   * centers it, and flips Y (because Unity is Y-up).
   */
  function makeTransform(canvas, bounds, pad = 20) {
    if (!bounds || bounds.width === undefined) {
      bounds = computeBounds(bounds);
    }

    const availW = Math.max(canvas.width - pad * 2, 10);
    const availH = Math.max(canvas.height - pad * 2, 10);

    const scale = Math.min(availW / bounds.width, availH / bounds.height);

    const centerWorldX = (bounds.minX + bounds.maxX) / 2;
    const centerWorldY = (bounds.minY + bounds.maxY) / 2;
    const canvasCenterX = canvas.width / 2;
    const canvasCenterY = canvas.height / 2;

    function toScreen(wx, wy) {
      return {
        x: canvasCenterX + (wx - centerWorldX) * scale,
        y: canvasCenterY - (wy - centerWorldY) * scale
      };
    }

    function toWorld(sx, sy) {
      return {
        x: centerWorldX + (sx - canvasCenterX) / scale,
        y: centerWorldY - (sy - canvasCenterY) / scale
      };
    }

    return {
      scale,
      bounds,
      worldW: bounds.width,
      worldH: bounds.height,
      centerWorldX,
      centerWorldY,
      canvasCenterX,
      canvasCenterY,
      toScreen,
      toWorld
    };
  }

  /**
   * Draws the entire level and overlaid faults.
   */
  function drawMap(canvas, level, faults = [], selectedFaultId = null) {
    if (!canvas) return null;

    // Handle devicePixelRatio for razor-sharp rendering on 4K displays
    const dpr = window.devicePixelRatio || 1;
    const container = canvas.parentElement || canvas;
    const displayW = Math.floor(container.clientWidth) || Math.floor(canvas.getBoundingClientRect().width) || 300;
    const displayH = Math.floor(container.clientHeight) || Math.floor(canvas.getBoundingClientRect().height) || 300;

    const targetW = Math.floor(displayW * dpr);
    const targetH = Math.floor(displayH * dpr);

    if (canvas.width !== targetW || canvas.height !== targetH) {
      canvas.width = targetW;
      canvas.height = targetH;
    }

    const ctx = canvas.getContext("2d");
    if (!ctx) return null;

    ctx.imageSmoothingEnabled = false;

    // 1. Flat blue background (matching Unity Camera)
    ctx.fillStyle = COLORS.background;
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    if (!level) return null;

    const bounds = computeBounds(level);
    const pad = 16 * dpr;
    const transform = makeTransform(canvas, bounds, pad);
    const elements = Array.isArray(level) ? level : (level.elements || []);

    // 2. Draw order: floors, then walls, then triggers/objects, then player, then fault markers
    const floors = [];
    const walls = [];
    const triggersAndObjects = [];
    let playerObj = null;

    for (let i = 0; i < elements.length; i++) {
      const e = elements[i];
      const name = (e.name || "").toUpperCase();

      if (name.includes("PLAYER")) {
        playerObj = e;
      } else if (
        name.includes("KEY_01") ||
        name === "B1" ||
        name === "B2" ||
        name.includes("EXIT_DOOR") ||
        name.includes("EXIT_01") ||
        e.type === "trigger"
      ) {
        triggersAndObjects.push(e);
      } else if (e.type === "floor" && !name.includes("WALL") && !name.includes("CORR")) {
        floors.push(e);
      } else {
        walls.push(e);
      }
    }

    function drawElementRect(e, color) {
      const w = Math.max(e.width * transform.scale, 1);
      const h = Math.max(e.height * transform.scale, 1);
      const centerScreen = transform.toScreen(e.x, e.y);
      const left = centerScreen.x - w / 2;
      const top = centerScreen.y - h / 2;

      ctx.fillStyle = color;
      ctx.fillRect(left, top, w, h);
    }

    // Step 3a: Floors
    for (let i = 0; i < floors.length; i++) {
      drawElementRect(floors[i], "rgba(255, 255, 255, 0.08)");
    }

    // Step 3b: Walls (white, with amber start room tint)
    for (let i = 0; i < walls.length; i++) {
      const e = walls[i];
      const name = (e.name || "").toUpperCase();
      let color = COLORS.wall;
      if (name === "WALL_01" || name === "WALL_03" || name === "WALL_04") {
        color = COLORS.startRoomWall;
      }
      drawElementRect(e, color);
    }

    // Step 3c: Triggers and Interactive Colored Objects
    for (let i = 0; i < triggersAndObjects.length; i++) {
      const e = triggersAndObjects[i];
      const name = (e.name || "").toUpperCase();

      if (name.includes("EXIT_01")) {
        drawElementRect(e, COLORS.exit);
      } else if (name.includes("EXIT_DOOR")) {
        drawElementRect(e, COLORS.door);
      } else if (name.includes("KEY_01")) {
        drawElementRect(e, COLORS.key);
      } else if (name === "B1") {
        drawElementRect(e, COLORS.button1);
      } else if (name === "B2") {
        drawElementRect(e, COLORS.button2);
      } else {
        drawElementRect(e, COLORS.wall);
      }
    }

    // Step 3d: Player dot (solid white)
    if (playerObj) {
      const pCenter = transform.toScreen(playerObj.x, playerObj.y);
      const pRadius = Math.max((playerObj.width * transform.scale) / 2, 4 * dpr);

      ctx.fillStyle = COLORS.player;
      ctx.beginPath();
      ctx.arc(pCenter.x, pCenter.y, pRadius, 0, Math.PI * 2);
      ctx.fill();
    }

    // Step 4: Fault markers (red rings) and Dark Pill Label
    if (Array.isArray(faults)) {
      for (let i = 0; i < faults.length; i++) {
        const f = faults[i];
        if (!f || !f.position) continue;

        const pos = transform.toScreen(f.position.x, f.position.y);
        const isSelected =
          Boolean(f.selected) ||
          (selectedFaultId &&
            (f.id === selectedFaultId ||
              f.faultID === selectedFaultId ||
              f.anomalyId === selectedFaultId));

        const ringRadius = (isSelected ? 10 : 6) * dpr;

        ctx.beginPath();
        ctx.arc(pos.x, pos.y, ringRadius, 0, Math.PI * 2);

        if (isSelected) {
          ctx.fillStyle = "rgba(255, 42, 42, 0.35)";
          ctx.fill();
          ctx.lineWidth = 2.5 * dpr;
          ctx.strokeStyle = COLORS.faultRingSelected;
          ctx.stroke();

          // Center dot
          ctx.beginPath();
          ctx.arc(pos.x, pos.y, 3 * dpr, 0, Math.PI * 2);
          ctx.fillStyle = "#ffffff";
          ctx.fill();

          // Dark semi-transparent pill behind label, clamped inside canvas
          const labelText = f.faultID || f.id || "FAULT";
          ctx.font = `bold ${Math.round(10 * dpr)}px monospace`;
          const textMetrics = ctx.measureText(labelText);
          const textW = textMetrics.width;
          const padX = 6 * dpr;
          const padY = 3 * dpr;
          const pillW = textW + padX * 2;
          const pillH = 13 * dpr + padY * 2;

          // Offset up and to the right of the marker
          let pillX = pos.x + 12 * dpr;
          let pillY = pos.y - 18 * dpr;

          // Clamp inside canvas bounds
          if (pillX + pillW > canvas.width - 6 * dpr) {
            pillX = canvas.width - pillW - 6 * dpr;
          }
          if (pillX < 6 * dpr) {
            pillX = 6 * dpr;
          }
          if (pillY < 6 * dpr) {
            pillY = pos.y + ringRadius + 6 * dpr; // Flip down if top edge hit
          }
          if (pillY + pillH > canvas.height - 6 * dpr) {
            pillY = canvas.height - pillH - 6 * dpr;
          }

          // Draw dark pill background
          ctx.fillStyle = "rgba(0, 0, 0, 0.78)";
          ctx.beginPath();
          if (ctx.roundRect) {
            ctx.roundRect(pillX, pillY, pillW, pillH, 4 * dpr);
          } else {
            ctx.rect(pillX, pillY, pillW, pillH);
          }
          ctx.fill();
          ctx.lineWidth = 1 * dpr;
          ctx.strokeStyle = "rgba(255, 42, 42, 0.85)";
          ctx.stroke();

          // Label text
          ctx.fillStyle = "#ffffff";
          ctx.textAlign = "center";
          ctx.textBaseline = "middle";
          ctx.fillText(labelText, pillX + pillW / 2, pillY + pillH / 2);
        } else {
          ctx.lineWidth = 1.8 * dpr;
          ctx.strokeStyle = "rgba(255, 42, 42, 0.80)";
          ctx.stroke();

          ctx.beginPath();
          ctx.arc(pos.x, pos.y, 2 * dpr, 0, Math.PI * 2);
          ctx.fillStyle = COLORS.faultRing;
          ctx.fill();
        }
      }
    }

    transform.dpr = dpr;
    return transform;
  }

  /**
   * Draws the visitation heatmap overlay with faint room geometry.
   */
  function drawHeatmap(canvas, level, heatmapData) {
    if (!canvas) return null;

    const dpr = window.devicePixelRatio || 1;
    const container = canvas.parentElement || canvas;
    const displayW = Math.floor(container.clientWidth) || Math.floor(canvas.getBoundingClientRect().width) || 300;
    const displayH = Math.floor(container.clientHeight) || Math.floor(canvas.getBoundingClientRect().height) || 300;

    const targetW = Math.floor(displayW * dpr);
    const targetH = Math.floor(displayH * dpr);

    if (canvas.width !== targetW || canvas.height !== targetH) {
      canvas.width = targetW;
      canvas.height = targetH;
    }

    const ctx = canvas.getContext("2d");
    if (!ctx) return null;

    ctx.imageSmoothingEnabled = false;

    // 1. Flat blue background matching Unity Game View
    ctx.fillStyle = COLORS.background;
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    if (!level) return null;

    const bounds = computeBounds(level);
    const pad = 16 * dpr;
    const transform = makeTransform(canvas, bounds, pad);
    const elements = Array.isArray(level) ? level : (level.elements || []);

    // 2. Faint wall outlines and room shapes so all rooms are recognizable
    for (let i = 0; i < elements.length; i++) {
      const e = elements[i];
      const name = (e.name || "").toUpperCase();

      const w = Math.max(e.width * transform.scale, 1);
      const h = Math.max(e.height * transform.scale, 1);
      const centerScreen = transform.toScreen(e.x, e.y);
      const left = centerScreen.x - w / 2;
      const top = centerScreen.y - h / 2;

      if (name.includes("PLAYER")) {
        const pRadius = Math.max((e.width * transform.scale) / 2, 3 * dpr);
        ctx.fillStyle = "rgba(255, 255, 255, 0.40)";
        ctx.beginPath();
        ctx.arc(centerScreen.x, centerScreen.y, pRadius, 0, Math.PI * 2);
        ctx.fill();
      } else if (name === "WALL_01" || name === "WALL_03" || name === "WALL_04") {
        // Start room amber walls (faint)
        ctx.fillStyle = "rgba(205, 137, 46, 0.25)";
        ctx.fillRect(left, top, w, h);
        ctx.strokeStyle = "rgba(205, 137, 46, 0.55)";
        ctx.lineWidth = 1 * dpr;
        ctx.strokeRect(left, top, w, h);
      } else if (name.includes("EXIT_DOOR")) {
        ctx.fillStyle = "rgba(30, 120, 193, 0.35)";
        ctx.fillRect(left, top, w, h);
        ctx.strokeStyle = "rgba(30, 120, 193, 0.65)";
        ctx.lineWidth = 1 * dpr;
        ctx.strokeRect(left, top, w, h);
      } else if (name.includes("EXIT_01")) {
        ctx.fillStyle = "rgba(84, 234, 35, 0.20)";
        ctx.fillRect(left, top, w, h);
        ctx.strokeStyle = "rgba(84, 234, 35, 0.45)";
        ctx.lineWidth = 1 * dpr;
        ctx.strokeRect(left, top, w, h);
      } else if (name.includes("KEY_01")) {
        ctx.fillStyle = "rgba(228, 112, 68, 0.30)";
        ctx.fillRect(left, top, w, h);
        ctx.strokeStyle = "rgba(228, 112, 68, 0.60)";
        ctx.lineWidth = 1 * dpr;
        ctx.strokeRect(left, top, w, h);
      } else if (name === "B1") {
        ctx.fillStyle = "rgba(176, 115, 243, 0.30)";
        ctx.fillRect(left, top, w, h);
        ctx.strokeStyle = "rgba(176, 115, 243, 0.60)";
        ctx.lineWidth = 1 * dpr;
        ctx.strokeRect(left, top, w, h);
      } else if (name === "B2") {
        ctx.fillStyle = "rgba(39, 184, 226, 0.30)";
        ctx.fillRect(left, top, w, h);
        ctx.strokeStyle = "rgba(39, 184, 226, 0.60)";
        ctx.lineWidth = 1 * dpr;
        ctx.strokeRect(left, top, w, h);
      } else if (e.type === "floor") {
        ctx.fillStyle = "rgba(255, 255, 255, 0.05)";
        ctx.fillRect(left, top, w, h);
      } else {
        // Standard white walls (faint)
        ctx.fillStyle = "rgba(255, 255, 255, 0.20)";
        ctx.fillRect(left, top, w, h);
        ctx.strokeStyle = "rgba(255, 255, 255, 0.45)";
        ctx.lineWidth = 1 * dpr;
        ctx.strokeRect(left, top, w, h);
      }
    }

    // 3. Semi-transparent green visitation heatmap cells
    let totalVisits = 0;
    if (heatmapData && Array.isArray(heatmapData.cells)) {
      const cellSizeWorld = heatmapData.cell_size || 0.5;
      const cellPx = Math.max(cellSizeWorld * transform.scale, 1.5);

      for (let i = 0; i < heatmapData.cells.length; i++) {
        const cell = heatmapData.cells[i];
        const visits = cell.visits || 0;
        totalVisits += visits;

        const pos = transform.toScreen(cell.world_x, cell.world_y);
        const left = pos.x - cellPx / 2;
        const top = pos.y - cellPx / 2;

        const norm = Math.min(Math.max((visits - 1) / 9.0, 0), 1.0);
        const alpha = 0.25 + norm * 0.60;

        ctx.fillStyle = `rgba(0, 255, 65, ${alpha.toFixed(2)})`;
        ctx.fillRect(left, top, cellPx, cellPx);

        if (visits >= 5) {
          ctx.strokeStyle = `rgba(0, 255, 65, ${Math.min(alpha + 0.2, 1.0).toFixed(2)})`;
          ctx.lineWidth = 0.5 * dpr;
          ctx.strokeRect(left, top, cellPx, cellPx);
        }
      }
    }

    transform.dpr = dpr;
    transform.totalVisits = totalVisits;
    transform.cellCount = (heatmapData && heatmapData.cells) ? heatmapData.cells.length : 0;
    return transform;
  }

  const mapRenderer = {
    COLORS,
    computeBounds,
    makeTransform,
    drawMap,
    drawHeatmap
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = mapRenderer;
  } else {
    global.mapRenderer = mapRenderer;
  }
})(typeof window !== "undefined" ? window : this);
