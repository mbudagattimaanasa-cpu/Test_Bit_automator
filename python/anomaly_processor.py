#!/usr/bin/env python3
"""Organize frozen watchdog evidence locally. Does not re-evaluate oracle rules."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
import sys
from typing import Any, Iterable, Optional

import paths

PROCESSED_INDEX_NAME = ".processed_ids.json"
REQUIRED_FIELDS = ("anomalyId", "ruleId", "timestamp")


class EvidenceError(ValueError):
    pass


def load_json_object(path: str) -> dict[str, Any]:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            raw = handle.read()
    except OSError as exc:
        raise EvidenceError(f"Cannot read {path}: {exc}") from exc
    try:
        decoded = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise EvidenceError(f"Malformed JSON in {path}: {exc}") from exc
    if not isinstance(decoded, dict):
        raise EvidenceError(f"{path} is not a JSON object")
    return decoded


def validate_evidence(payload: dict[str, Any], *, source: str = "") -> dict[str, Any]:
    missing = [field for field in REQUIRED_FIELDS if field not in payload]
    if missing:
        raise EvidenceError(f"Missing fields {missing} in {source or 'payload'}")
    anomaly_id = str(payload["anomalyId"]).strip()
    if not anomaly_id:
        raise EvidenceError("anomalyId is empty")
    return payload


def iter_evidence_files(evidence_dir: str) -> list[str]:
    if not os.path.isdir(evidence_dir):
        return []
    files = [
        os.path.join(evidence_dir, name)
        for name in os.listdir(evidence_dir)
        if name.lower().endswith(".json")
    ]
    files.sort()
    return files


def load_jsonl_records(path: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except OSError:
        return records
    for line_no, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line:
            continue
        try:
            decoded = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(decoded, dict):
            continue
        try:
            records.append(validate_evidence(decoded, source=f"{path}:{line_no}"))
        except EvidenceError:
            continue
    return records


def load_processed_ids(index_path: str) -> set[str]:
    if not os.path.isfile(index_path):
        return set()
    try:
        with open(index_path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return set()
    if isinstance(data, list):
        return {str(item) for item in data}
    if isinstance(data, dict) and isinstance(data.get("ids"), list):
        return {str(item) for item in data["ids"]}
    return set()


def save_processed_ids(index_path: str, ids: Iterable[str]) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(index_path)) or ".", exist_ok=True)
    payload = {"ids": sorted(set(ids))}
    tmp = index_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
    os.replace(tmp, index_path)


def default_bug_reports_path() -> str:
    return os.path.join(paths.bridge_dir(), "bug_reports.jsonl")


def normalize_bug_report(
    record: dict[str, Any],
    index: int,
    *,
    iso_timestamp: Optional[str] = None,
) -> dict[str, Any]:
    """Normalize a Unity BugReportManager JSONL record into the ANOM-*.json schema."""
    rule_id = str(record.get("bugType", "")).strip()
    if not rule_id:
        raise EvidenceError("Missing bugType in bug_reports record")

    game_time = float(record.get("timestamp", 0.0))
    px = float(record.get("playerX", 0.0))
    py = float(record.get("playerY", 0.0))
    has_key = bool(record.get("hasKey", False))
    b1 = bool(record.get("button1Pressed", False))
    b2 = bool(record.get("button2Pressed", False))
    exit_unlocked = bool(record.get("exitUnlocked", False))
    ts = iso_timestamp or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    anomaly_id = f"ANOM-live-{index}-{rule_id}"
    severity = "medium" if rule_id in ("HUD_STATE_MISMATCH", "STUCK") else "high"
    snapshot = {
        "playerX": px,
        "playerY": py,
        "gameTime": round(game_time, 3),
        "hasKey": has_key,
        "button1Pressed": b1,
        "button2Pressed": b2,
        "exitUnlocked": exit_unlocked,
    }
    return {
        "anomalyId": anomaly_id,
        "ruleId": rule_id,
        "ruleName": rule_id.replace("_", " ").title(),
        "timestamp": ts,
        "testRunId": "live",
        "gameTime": round(game_time, 3),
        "severity": severity,
        "detectionStatus": "confirmed",
        "summary": str(record.get("description") or rule_id),
        "playerX": px,
        "playerY": py,
        "expected": {},
        "observed": {
            "playerX": px,
            "playerY": py,
            "hasKey": has_key,
            "button1Pressed": b1,
            "button2Pressed": b2,
            "exitUnlocked": exit_unlocked,
        },
        "recentActions": [],
        "stateSnapshots": [snapshot],
        "seededBugs": {},
        "limitations": "Captured from live Unity BugReportManager (bridge/bug_reports.jsonl).",
    }


def load_bug_reports(path: str) -> list[dict[str, Any]]:
    """Read and normalize records from Unity's bridge/bug_reports.jsonl."""
    records: list[dict[str, Any]] = []
    if not path or not os.path.isfile(path):
        return records
    try:
        mtime = os.path.getmtime(path)
        iso_ts = datetime.fromtimestamp(mtime, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except OSError:
        return records

    idx = 0
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        try:
            decoded = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(decoded, dict):
            continue
        try:
            idx += 1
            records.append(validate_evidence(normalize_bug_report(decoded, idx, iso_timestamp=iso_ts), source=path))
        except (EvidenceError, TypeError, ValueError):
            idx -= 1
            continue
    return records


def write_live_evidence_files(evidence_dir: str, live_records: list[dict[str, Any]]) -> list[str]:
    """Write normalized ANOM-live-*.json files to evidence_dir atomically."""
    os.makedirs(evidence_dir, exist_ok=True)
    written: list[str] = []
    new_names = {f"{rec['anomalyId']}.json" for rec in live_records}
    for name in os.listdir(evidence_dir):
        if name.startswith("ANOM-live-") and name.endswith(".json") and name not in new_names:
            try:
                os.remove(os.path.join(evidence_dir, name))
            except OSError:
                pass
    for rec in live_records:
        out_path = os.path.join(evidence_dir, f"{rec['anomalyId']}.json")
        tmp_path = out_path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(rec, handle, indent=2)
        os.replace(tmp_path, out_path)
        written.append(out_path)
    return written


def collect_evidence(
    *,
    evidence_dir: str,
    anomaly_log: str,
    bug_reports_log: Optional[str] = None,
) -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    for path in iter_evidence_files(evidence_dir):
        try:
            payload = validate_evidence(load_json_object(path), source=path)
        except EvidenceError:
            continue
        payload = dict(payload)
        payload["_sourcePath"] = path
        by_id[str(payload["anomalyId"])] = payload
    for record in load_jsonl_records(anomaly_log):
        anomaly_id = str(record["anomalyId"])
        if anomaly_id not in by_id:
            by_id[anomaly_id] = record
    if bug_reports_log:
        for record in load_bug_reports(bug_reports_log):
            anomaly_id = str(record["anomalyId"])
            by_id[anomaly_id] = record
    return [by_id[key] for key in sorted(by_id)]


def summarize(payload: dict[str, Any]) -> str:
    return (
        f"{payload.get('anomalyId')}  rule={payload.get('ruleId')}  "
        f"status={payload.get('detectionStatus', '?')}  "
        f"severity={payload.get('severity', '?')}  "
        f"time={payload.get('timestamp')}"
    )


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Inspect frozen watchdog evidence")
    parser.add_argument("--evidence-dir", default=paths.evidence_dir())
    parser.add_argument("--anomaly-log", default=paths.anomaly_log_path())
    parser.add_argument("--bug-reports", default=default_bug_reports_path())
    parser.add_argument("--list", action="store_true", help="Print one line per anomaly")
    parser.add_argument("--id", dest="anomaly_id", default=None)
    parser.add_argument(
        "--mark-processed",
        action="store_true",
        help="Record listed IDs so later report generation can skip them",
    )
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)
    live_records = load_bug_reports(args.bug_reports)
    if live_records:
        write_live_evidence_files(args.evidence_dir, live_records)
    records = collect_evidence(
        evidence_dir=args.evidence_dir,
        anomaly_log=args.anomaly_log,
        bug_reports_log=args.bug_reports,
    )
    if args.anomaly_id:
        records = [item for item in records if str(item.get("anomalyId")) == args.anomaly_id]
        if not records:
            print(f"No evidence found for {args.anomaly_id}", file=sys.stderr)
            return 1
        print(json.dumps(records[0], indent=2))
        return 0
    if not records:
        print("No valid anomaly evidence found.")
        return 0
    index_path = os.path.join(args.evidence_dir, PROCESSED_INDEX_NAME)
    processed = load_processed_ids(index_path)
    newly: list[str] = []
    for payload in records:
        anomaly_id = str(payload["anomalyId"])
        marker = "processed" if anomaly_id in processed else "new"
        print(f"[{marker}] {summarize(payload)}")
        if anomaly_id not in processed:
            newly.append(anomaly_id)
    if args.mark_processed and newly:
        processed.update(newly)
        save_processed_ids(index_path, processed)
        print(f"Marked {len(newly)} anomaly IDs as processed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
