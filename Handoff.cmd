@echo off
setlocal
set "PYTHONUTF8=1"
pushd "%~dp0"
".venv\Scripts\python.exe" -m demo.handoff
if errorlevel 1 pause
popd
