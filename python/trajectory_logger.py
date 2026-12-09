"""Trajectory logger for autonomous exploration agents.

Logs per-tick trajectory records to trajectory_<runId>_<agent>.jsonl.
Schema:
{
  seq: int,
  tick: int,
  gameTime: float,
  command: str,
  pos_before: [x, y],
  pos_after: [x, y],
  cell_before: [cx, cy],
  cell_after: [cx, cy],
  candidates?: [ { action, novelty, proximity, visitCount, reversalPenalty, utility, blocked }, ... ],
  chosen?: str,
  bumped: bool
}
"""

from __future__ import annotations

import json
import os
from typing import Any, Optional


class TrajectoryLogger:
    def __init__(self, file_path: str):
        self.file_path = file_path
        self.pending_record: Optional[dict[str, Any]] = None
        dir_name = os.path.dirname(os.path.abspath(file_path)) or "."
        os.makedirs(dir_name, exist_ok=True)
        # Initialize or truncate the file for a clean run
        with open(self.file_path, "w", encoding="utf-8") as f:
            pass

    def log_tick(
        self,
        *,
        seq: int,
        tick: int,
        game_time: float,
        command: str,
        pos_before: tuple[float, float] | list[float],
        cell_before: tuple[int, int] | list[int],
        candidates: Optional[list[dict[str, Any]]] = None,
        chosen: Optional[str] = None,
        bumped: Optional[bool] = None,
    ) -> None:
        """Record the start of a tick. Closes previous pending record with pos_after."""
        px = round(float(pos_before[0]), 3)
        py = round(float(pos_before[1]), 3)
        cx = int(cell_before[0])
        cy = int(cell_before[1])

        # Complete and write the previous tick's record
        if self.pending_record is not None:
            self.pending_record["pos_after"] = [px, py]
            self.pending_record["cell_after"] = [cx, cy]
            self._write(self.pending_record)
            self.pending_record = None

        record: dict[str, Any] = {
            "seq": int(seq),
            "tick": int(tick),
            "gameTime": round(float(game_time), 3),
            "command": str(command),
            "pos_before": [px, py],
            "pos_after": [px, py],  # default fallback if final tick
            "cell_before": [cx, cy],
            "cell_after": [cx, cy],  # default fallback if final tick
        }
        if candidates is not None:
            record["candidates"] = candidates
        if chosen is not None:
            record["chosen"] = str(chosen)
        if bumped is not None:
            record["bumped"] = bool(bumped)

        self.pending_record = record

    def update_last_pos_after(
        self,
        pos_after: tuple[float, float] | list[float],
        cell_after: tuple[int, int] | list[int],
        bumped: Optional[bool] = None,
    ) -> None:
        """Explicitly update the destination for the pending record."""
        if self.pending_record is not None:
            self.pending_record["pos_after"] = [round(float(pos_after[0]), 3), round(float(pos_after[1]), 3)]
            self.pending_record["cell_after"] = [int(cell_after[0]), int(cell_after[1])]
            if bumped is not None:
                self.pending_record["bumped"] = bool(bumped)
            else:
                cmd = self.pending_record.get("command", "")
                is_move = cmd in ("MOVE_UP", "MOVE_DOWN", "MOVE_LEFT", "MOVE_RIGHT")
                cb = self.pending_record.get("cell_before", [0, 0])
                ca = self.pending_record.get("cell_after", [0, 0])
                self.pending_record["bumped"] = bool(is_move and cb == ca)

    def flush(self) -> None:
        """Flush any pending record on shutdown."""
        if self.pending_record is not None:
            self._write(self.pending_record)
            self.pending_record = None

    def _finalize_record(self, record: dict[str, Any]) -> None:
        if "bumped" not in record or record["bumped"] is None:
            cmd = record.get("command", "")
            is_move = cmd in ("MOVE_UP", "MOVE_DOWN", "MOVE_LEFT", "MOVE_RIGHT")
            cb = record.get("cell_before", [0, 0])
            ca = record.get("cell_after", [0, 0])
            record["bumped"] = bool(is_move and cb == ca)

    def _write(self, record: dict[str, Any]) -> None:
        self._finalize_record(record)
        try:
            with open(self.file_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record) + "\n")
        except OSError:
            pass
