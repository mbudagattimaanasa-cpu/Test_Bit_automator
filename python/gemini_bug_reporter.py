#!/usr/bin/env python3
"""Turn frozen anomaly evidence into a Markdown QA ticket.

Gemini is optional. A local fallback report is always available and never
presents model text as an observed fact.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any, Optional

import paths
from anomaly_processor import (
    PROCESSED_INDEX_NAME,
    EvidenceError,
    load_json_object,
    load_processed_ids,
    save_processed_ids,
    validate_evidence,
)

DEFAULT_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
MAX_ACTIONS_IN_PROMPT = 20
MAX_SNAPSHOTS_IN_PROMPT = 8


class ReporterError(RuntimeError):
    pass


def build_local_report(payload: dict[str, Any], *, gemini_note: str = "") -> str:
    anomaly_id = payload.get("anomalyId", "unknown")
    title = payload.get("title") or payload.get("ruleName") or payload.get("ruleId") or "Watchdog anomaly"
    expected = payload.get("expected") or payload.get("expectedState") or "Not recorded."
    observed = payload.get("observed") or payload.get("observedState") or "Not recorded."
    limitations = payload.get("limitations") or (
        "Reproduction is best-effort from recorded actions and snapshots. "
        "Deterministic replay is not guaranteed."
    )
    actions = payload.get("recentActions") or payload.get("actionHistory") or []
    snapshots = payload.get("stateSnapshots") or payload.get("recentStates") or []
    bugs = payload.get("seededBugs") or payload.get("seededBugConfiguration") or {}
    steps = reproduction_steps(actions)
    lines = [
        f"# BUG: {title}",
        "",
        f"- Anomaly ID: `{anomaly_id}`",
        f"- Timestamp: `{payload.get('timestamp', 'unknown')}`",
        f"- Test run: `{payload.get('testRunId', 'unknown')}`",
        f"- Rule: `{payload.get('ruleId', 'unknown')}` ({payload.get('ruleName', '')})",
        f"- Detection status: `{payload.get('detectionStatus', 'unknown')}`",
        f"- Severity (from watchdog evidence): `{payload.get('severity', 'unknown')}`",
        "",
        "## Summary",
        "",
        str(payload.get("summary") or f"Watchdog rule `{payload.get('ruleId')}` captured an invariant or timeout failure."),
        "",
        "## Expected behavior",
        "",
        _as_block(expected),
        "",
        "## Actual observed behavior",
        "",
        _as_block(observed),
        "",
        "## Reproduction steps (from recorded actions)",
        "",
    ]
    lines.extend(steps)
    lines.extend(
        [
            "",
            "## Seeded-bug configuration",
            "",
            "```json",
            json.dumps(bugs, indent=2, default=str),
            "```",
            "",
            "## Recent action history",
            "",
            "```json",
            json.dumps(actions[-MAX_ACTIONS_IN_PROMPT:], indent=2, default=str),
            "```",
            "",
            "## Relevant state snapshots",
            "",
            "```json",
            json.dumps(snapshots[-MAX_SNAPSHOTS_IN_PROMPT:], indent=2, default=str),
            "```",
            "",
            "## Potential root cause",
            "",
            "**Hypothesis, not an observed fact.** "
            + str(
                payload.get("hypothesisHint")
                or "Inspect whether a seeded bug is enabled and whether the recorded transition matches the watchdog rule."
            ),
            "",
            "## Suggested investigation",
            "",
            "- Confirm the seeded-bug flags at the recorded timestamp.",
            "- Replay the recorded command sequence against a fresh Play-mode session.",
            "- Compare expected vs observed fields without changing gameplay code.",
            "",
            "## Missing evidence and limitations",
            "",
            str(limitations),
            "",
        ]
    )
    if gemini_note:
        lines.extend(["## Gemini reporting note", "", gemini_note, ""])
    return "\n".join(lines).rstrip() + "\n"


def reproduction_steps(actions: Any) -> list[str]:
    if not isinstance(actions, list) or not actions:
        return ["- No recorded actions were present in the frozen payload. Do not invent steps."]
    steps = ["- Launch the Unity test scene in Play mode with the same seeded-bug flags."]
    for index, item in enumerate(actions[-MAX_ACTIONS_IN_PROMPT:], start=1):
        if isinstance(item, dict):
            command = item.get("command") or item.get("action") or "UNKNOWN"
            extra = ""
            if "playerX" in item and "playerY" in item:
                extra = f" (player at {item.get('playerX')}, {item.get('playerY')})"
            steps.append(f"- {index}. Issue `{command}`{extra}.")
        else:
            steps.append(f"- {index}. Issue `{item}`.")
    steps.append("- Observe whether the watchdog rule listed in this ticket fires again.")
    return steps


def _as_block(value: Any) -> str:
    if isinstance(value, (dict, list)):
        return "```json\n" + json.dumps(value, indent=2, default=str) + "\n```"
    return str(value)


def compact_prompt_payload(payload: dict[str, Any]) -> dict[str, Any]:
    compact = {
        "anomalyId": payload.get("anomalyId"),
        "timestamp": payload.get("timestamp"),
        "testRunId": payload.get("testRunId"),
        "ruleId": payload.get("ruleId"),
        "ruleName": payload.get("ruleName"),
        "severity": payload.get("severity"),
        "detectionStatus": payload.get("detectionStatus"),
        "expected": payload.get("expected") or payload.get("expectedState"),
        "observed": payload.get("observed") or payload.get("observedState"),
        "summary": payload.get("summary"),
        "seededBugs": payload.get("seededBugs") or payload.get("seededBugConfiguration"),
        "recentActions": (payload.get("recentActions") or payload.get("actionHistory") or [])[
            -MAX_ACTIONS_IN_PROMPT:
        ],
        "stateSnapshots": (payload.get("stateSnapshots") or payload.get("recentStates") or [])[
            -MAX_SNAPSHOTS_IN_PROMPT:
        ],
        "limitations": payload.get("limitations"),
    }
    return compact


def call_gemini(payload: dict[str, Any], *, model: str) -> str:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise ReporterError("GEMINI_API_KEY is not set")
    try:
        from google import genai
    except ImportError as exc:
        raise ReporterError("google-genai is not installed. Run: pip install google-genai") from exc
    prompt = (
        "You are writing a QA ticket from frozen watchdog evidence for a 2D game test.\n"
        "Use only the JSON evidence. Do not invent actions, timestamps, or causes.\n"
        "Mark any root-cause discussion as a hypothesis.\n"
        "Return Markdown with: title, anomaly id, timestamp, severity, summary, "
        "expected, actual, reproduction steps, telemetry, action history, "
        "hypothesis, suggested investigation, missing evidence.\n\n"
        f"{json.dumps(compact_prompt_payload(payload), indent=2, default=str)}\n"
    )
    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(model=model, contents=prompt)
    except Exception as exc:  # network, rate limit, auth
        raise ReporterError(f"Gemini request failed: {exc}") from exc
    text = getattr(response, "text", None)
    if not text or not str(text).strip():
        raise ReporterError("Gemini returned an empty response")
    return str(text).strip() + "\n"


def report_path(reports_dir: str, anomaly_id: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(anomaly_id))
    return os.path.join(reports_dir, f"BUG_{safe}.md")


def write_report(path: str, markdown: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(markdown)
    os.replace(tmp, path)


def generate_report(
    payload: dict[str, Any],
    *,
    reports_dir: str,
    model: str,
    local_only: bool,
    force: bool,
) -> tuple[str, str]:
    anomaly_id = str(payload["anomalyId"])
    out_path = report_path(reports_dir, anomaly_id)
    index_path = os.path.join(os.path.dirname(out_path) or ".", PROCESSED_INDEX_NAME)
    processed = load_processed_ids(index_path)
    if os.path.isfile(out_path) and not force:
        raise ReporterError(f"Report already exists: {out_path} (use --force to overwrite)")
    if anomaly_id in processed and not force and os.path.isfile(out_path):
        raise ReporterError(f"Anomaly {anomaly_id} already processed")
    gemini_note = ""
    markdown = build_local_report(payload)
    if not local_only:
        try:
            markdown = call_gemini(payload, model=model)
            gemini_note = ""
        except ReporterError as exc:
            gemini_note = (
                f"Gemini was not used ({exc}). This file is the local fallback. "
                "Source evidence was not modified."
            )
            markdown = build_local_report(payload, gemini_note=gemini_note)
    write_report(out_path, markdown)
    processed.add(anomaly_id)
    save_processed_ids(index_path, processed)
    return out_path, markdown


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate Markdown QA tickets from frozen evidence")
    parser.add_argument("--input", default=None, help="Path to a frozen anomaly JSON payload")
    parser.add_argument("--all", action="store_true", help="Process all frozen evidence from evidence dir and anomaly log")
    parser.add_argument("--out-dir", default=paths.reports_dir())
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--local", action="store_true", help="Skip Gemini even if credentials exist")
    parser.add_argument("--force", action="store_true")
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)
    if args.all:
        import anomaly_processor
        collected = anomaly_processor.collect_evidence(
            evidence_dir=paths.evidence_dir(),
            anomaly_log=paths.anomaly_log_path(),
        )
        if not collected:
            print("No anomaly evidence found in evidence/ or anomaly log.")
            return 0
        written = 0
        for item in collected:
            try:
                path, _ = generate_report(
                    item,
                    reports_dir=args.out_dir,
                    model=args.model,
                    local_only=args.local,
                    force=args.force,
                )
                print(f"Wrote {path}")
                written += 1
            except ReporterError as exc:
                print(f"Skipping {item.get('anomalyId')}: {exc}")
        print(f"Processed {written} anomaly reports.")
        return 0

    if not args.input:
        print("Error: either --input <file> or --all must be specified.", file=sys.stderr)
        return 1

    try:
        payload = validate_evidence(load_json_object(args.input), source=args.input)
        path, _markdown = generate_report(
            payload,
            reports_dir=args.out_dir,
            model=args.model,
            local_only=args.local,
            force=args.force,
        )
    except (EvidenceError, ReporterError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(f"Wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
