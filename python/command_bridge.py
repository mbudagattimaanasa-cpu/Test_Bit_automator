"""File-based command protocol shared with Unity PlayerMovement.cs."""

from __future__ import annotations

import os
import tempfile
import time
from typing import Iterable

SUPPORTED_COMMANDS = (
    "MOVE_UP",
    "MOVE_DOWN",
    "MOVE_LEFT",
    "MOVE_RIGHT",
    "INTERACT",
    "STOP",
)

# Unity treats the file contents as a held direction until STOP, a newer
# command, or a stale-file timeout. Rewriting the same command is optional
# and used only as a heartbeat so Unity does not treat the agent as dead.


def normalize_command(raw: str) -> str | None:
    token = raw.strip().split()[0].upper() if raw.strip() else ""
    if token in SUPPORTED_COMMANDS:
        return token
    return None


def write_command(path: str, command: str) -> str:
    """Atomically replace the command file with one supported token.

    Uses os.replace on a tempfile in the same directory. Compatible with the
    Unity reader, which opens the file briefly with shared read access and
    does not keep a long-lived handle.
    """
    normalized = normalize_command(command)
    if normalized is None:
        raise ValueError(f"Unsupported command: {command!r}")
    directory = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".ai_command_", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(normalized + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        last_err: OSError | None = None
        for attempt in range(10):
            try:
                os.replace(tmp_path, path)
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
    return normalized


def write_stop_if_possible(path: str) -> None:
    """Best-effort STOP on shutdown. Never overwrite a newer STOP/command if replace fails."""
    try:
        write_command(path, "STOP")
    except OSError:
        pass
