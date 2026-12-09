@echo off
setlocal enabledelayedexpansion
title Unity 6 2D Game QA Testing System

cd /d "%~dp0"

echo =====================================================================
echo    Lightweight Automated Testing for Unity 6 2D Games
echo    Agent-Based Approach with Rule-Driven Watchdog Oracles
echo =====================================================================
echo.
echo Unity Project Path:   C:\MiniProject\My project
echo Playable Scene:       Assets/Scenes/Level_01.unity
echo Python Agent Dir:     %CD%
echo Shared Bridge Dir:    %CD%\bridge
echo Evidence Dir:         %CD%\evidence
echo Reports Dir:          %CD%\reports
echo.
echo PREREQUISITE (For Live Unity Testing):
echo   1. Open Unity Hub and launch "C:\MiniProject\My project" in Unity 6.
echo   2. Open "Assets/Scenes/Level_01.unity" and click Play.
echo.
echo =====================================================================
echo Select an action:
echo   [1] Run Utility-Based Exploration Agent (Novelty + Proximity)
echo   [2] Run Baseline Random Testing Fuzzer (50 steps)
echo   [3] Process Anomalies and Generate Markdown QA Tickets
echo   [4] Inspect Watchdog Anomalies (Terminal List)
echo   [5] Launch Live Web Dashboard (http://127.0.0.1:8050)
echo   [6] Run Full Python Test Suite (Unittest)
echo   [7] Run Offline Telemetry Simulator (Dry-Run / Demo Tool)
echo   [8] Exit
echo =====================================================================
set /p choice="Enter choice [1-8]: "

if "%choice%"=="1" goto run_utility
if "%choice%"=="2" goto run_random
if "%choice%"=="3" goto run_reporter
if "%choice%"=="4" goto run_list
if "%choice%"=="5" goto run_dashboard
if "%choice%"=="6" goto run_tests
if "%choice%"=="7" goto run_sim
if "%choice%"=="8" goto end

echo Invalid choice. Exiting.
goto end

:run_utility
echo.
echo Starting Utility Agent...
echo Press Ctrl+C at any time to safely stop and write STOP command.
python python\run_utility_agent.py
goto done

:run_random
echo.
echo Starting Random Fuzzer (50 actions, seed 42)...
python python\random_tester.py --max-actions 50 --seed 42
goto done

:run_reporter
echo.
echo Generating QA reports from evidence directory...
python python\gemini_bug_reporter.py --all --local
goto done

:run_list
echo.
echo Collected Watchdog Evidence:
python python\anomaly_processor.py --list
goto done

:run_dashboard
echo.
echo Starting Live Web Dashboard at http://127.0.0.1:8050 ...
python dashboard.py
goto done

:run_tests
echo.
echo Running Python Test Suite...
python -m unittest discover -s python\tests
goto done

:run_sim
echo.
echo Running Offline Telemetry Simulator (30 seconds)...
python python\simulate_telemetry.py 30
goto done

:done
echo.
echo Action completed.
pause
goto end

:end
endlocal
