@echo off
setlocal
set "PYTHONUTF8=1"
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Install Python and set up the local environment as described in README.md.
  pause
  exit /b 1
)
set "PROJECT=%~f1"
pushd "%~dp0"
if "%PROJECT%"=="" (
  "%PY%" -m repopin.workbench
) else (
  "%PY%" -m repopin.workbench "%PROJECT%"
)
if errorlevel 1 pause
popd
