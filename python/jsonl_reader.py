"""Bounded-memory reader for Unity's appending JSONL telemetry stream."""

from __future__ import annotations

import json
import math
import os
from typing import Any, Optional

# Only the tail of the growing log is inspected. Records larger than this are
# treated as malformed. Search depth is bounded so a corrupt log cannot stall
# the agent.
MAX_TAIL_BYTES = 262144
MAX_SCAN_LINES = 250
MAX_RECORD_BYTES = 32768


class JsonlStateReader:
    """Retrieve the last valid, complete JSON object from a JSONL file.

    Incomplete trailing writes (Unity appending) are skipped. The same file
    offset is not treated as a new observation by callers; this class only
    returns decoded objects.
    """

    def __init__(
        self,
        path: str,
        *,
        max_tail_bytes: int = MAX_TAIL_BYTES,
        max_scan_lines: int = MAX_SCAN_LINES,
    ) -> None:
        self.path = path
        self.max_tail_bytes = max_tail_bytes
        self.max_scan_lines = max_scan_lines

    def read_last_state(self) -> Optional[dict[str, Any]]:
        try:
            size = os.path.getsize(self.path)
        except OSError:
            return None
        if size <= 0:
            return None
        try:
            with open(self.path, "rb") as handle:
                tail_size = min(size, self.max_tail_bytes)
                handle.seek(size - tail_size)
                payload = handle.read(tail_size)
        except OSError:
            return None
        if not payload:
            return None
        text = payload.decode("utf-8", errors="replace")
        lines = text.splitlines()
        # If the file did not start at a newline, the first split piece may be
        # a truncated older record. Drop it when we did not consume the whole file.
        if size > self.max_tail_bytes and lines:
            lines = lines[1:]
        scanned = 0
        for raw in reversed(lines):
            scanned += 1
            if scanned > self.max_scan_lines:
                break
            line = raw.strip()
            if not line:
                continue
            if len(line.encode("utf-8")) > MAX_RECORD_BYTES:
                continue
            state = parse_state_line(line)
            if state is not None:
                return state
        return None


def parse_state_line(line: str) -> Optional[dict[str, Any]]:
    try:
        decoded = json.loads(line)
    except json.JSONDecodeError:
        return None
    if not isinstance(decoded, dict):
        return None
    if not is_finite_coordinate(decoded.get("playerX")):
        return None
    if not is_finite_coordinate(decoded.get("playerY")):
        return None
    decoded["playerX"] = float(decoded["playerX"])
    decoded["playerY"] = float(decoded["playerY"])
    return decoded


def is_finite_coordinate(value: Any) -> bool:
    """Reject bools, strings, None, NaN, and infinities."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def telemetry_identity(state: dict[str, Any]) -> tuple[Any, ...]:
    """Identity used to ignore unchanged re-reads of the same telemetry row."""
    if "seq" in state:
        return ("seq", state.get("seq"), state.get("testRunId"))
    if "timestamp" in state:
        return ("timestamp", state.get("timestamp"), state.get("testRunId"))
    return (
        "xy",
        round(float(state["playerX"]), 4),
        round(float(state["playerY"]), 4),
        state.get("command"),
        state.get("hasKey"),
        state.get("button1Pressed"),
        state.get("gameTime"),
    )
