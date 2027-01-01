@echo off
rem Double-click to update the Digital Twin's knowledge. It asks before it pays or publishes.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Wayhall is not set up on this computer yet. See README.md.
  pause
  exit /b 1
)
rem One block, because an update can replace this file while it runs.
(
  ".venv\Scripts\python.exe" run.py projects/digital_twin/update_twin.py
  echo.
  pause
  exit /b
)
