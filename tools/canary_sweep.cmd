@echo off
REM Scheduled canary sweep wrapper. Registered as task "COMS-canary-sweep".
REM Appends to diag\canary_sweep.log so runs are auditable even when nobody is watching.
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
python tools\canary_sweep.py --coms --report diag\canary_last.json >> diag\canary_sweep.log 2>&1
