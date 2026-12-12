@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
if not exist ".venv\Scripts\python.exe" (
  echo Create a Python virtual environment in .venv first. See README.md.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m demo.self_review --interactive
pause
