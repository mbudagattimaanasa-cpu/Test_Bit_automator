"""Resolve repository-relative paths without assuming the process cwd."""

from __future__ import annotations

import os

_PYTHON_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(_PYTHON_DIR, os.pardir))


def bridge_dir() -> str:
    """Shared command/telemetry folder.

    Override with GAME_TEST_BRIDGE_DIR when Unity and Python cannot share the
    default ``<repo>/bridge`` directory.
    """
    override = os.environ.get("GAME_TEST_BRIDGE_DIR")
    if override:
        return os.path.abspath(override)
    return os.path.join(REPO_ROOT, "bridge")


def command_file_path() -> str:
    return os.path.join(bridge_dir(), "ai_command.txt")


def state_log_path() -> str:
    return os.path.join(bridge_dir(), "game_state_log.jsonl")


def anomaly_log_path() -> str:
    return os.path.join(bridge_dir(), "anomalies.jsonl")


def evidence_dir() -> str:
    override = os.environ.get("GAME_TEST_EVIDENCE_DIR")
    if override:
        return os.path.abspath(override)
    return os.path.join(REPO_ROOT, "evidence")


def weights_file_path() -> str:
    return os.path.join(evidence_dir(), "weights.json")


def live_telemetry_file_path() -> str:
    return os.path.join(evidence_dir(), "live_telemetry.json")


def heatmap_file_path() -> str:
    return os.path.join(evidence_dir(), "heatmap_latest.json")


def reports_dir() -> str:
    override = os.environ.get("GAME_TEST_REPORTS_DIR")
    if override:
        return os.path.abspath(override)
    return os.path.join(REPO_ROOT, "reports")
