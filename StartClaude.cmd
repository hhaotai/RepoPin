@echo off
setlocal
set "PYTHONUTF8=1"
set "AGENT=%~dp0.venv\Scripts\repopin-agent.exe"
if not exist "%AGENT%" (
  echo Install RepoPin with the mcp extra first. See README.md.
  pause
  exit /b 1
)
if "%~1"=="" (
  "%AGENT%" claude --choose
) else (
  "%AGENT%" claude "%~f1"
)
if errorlevel 1 pause
