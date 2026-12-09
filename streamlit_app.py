"""Streamlit-based live testing dashboard for the Unity 2D game testing agent."""

from __future__ import annotations

import json
import os
import sys
import time

_DIR = os.path.dirname(os.path.abspath(__file__))
_PYTHON_DIR = os.path.join(_DIR, "python")
if _PYTHON_DIR not in sys.path:
    sys.path.insert(0, _PYTHON_DIR)

try:
    import streamlit as st
except ImportError:
    st = None

import paths
import jsonl_reader
import anomaly_processor


def main():
    if st is None:
        print("Streamlit is not installed. Run 'pip install streamlit' or use 'python dashboard.py' instead.")
        return

    st.set_page_config(page_title="2D Game Testing Dashboard", layout="wide")
    st.title("🎮 2D Game Testing Agent - Live Telemetry & QA Dashboard")

    state_log = paths.state_log_path()
    cmd_file = paths.command_file_path()
    anom_log = paths.anomaly_log_path()

    reader = jsonl_reader.JsonlStateReader(state_log)
    last_state = reader.read_last_state()

    last_command = "STOP"
    cmd_mtime = None
    if os.path.isfile(cmd_file):
        try:
            cmd_mtime = os.path.getmtime(cmd_file)
            with open(cmd_file, "r", encoding="utf-8") as f:
                last_command = f.read().strip()
        except OSError:
            pass

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        if last_state:
            st.metric("Player Position", f"({last_state.get('playerX', 0):.2f}, {last_state.get('playerY', 0):.2f})")
        else:
            st.metric("Player Position", "N/A")

    with col2:
        st.metric("Active AI Command", last_command)

    with col3:
        if last_state:
            key_status = "Collected" if last_state.get("hasKey") else "Missing"
            exit_status = "Unlocked" if last_state.get("exitUnlocked") else "Locked"
            st.metric("Objectives", f"Key: {key_status} | Exit: {exit_status}")
        else:
            st.metric("Objectives", "Waiting...")

    # Anomalies
    anomalies = anomaly_processor.collect_evidence(
        evidence_dir=paths.evidence_dir(),
        anomaly_log=paths.anomaly_log_path()
    )
    with col4:
        st.metric("Anomalies Detected", len(anomalies))

    st.subheader("Anomalies & QA Evidence")
    if anomalies:
        for anom in reversed(anomalies):
            with st.expander(f"⚠️ [{anom.get('ruleId')}] {anom.get('anomalyId')}"):
                st.json(anom)
    else:
        st.info("No anomalies detected yet. Run an agent against the Unity game.")

    time.sleep(1)
    st.rerun()


if __name__ == "__main__":
    main()
