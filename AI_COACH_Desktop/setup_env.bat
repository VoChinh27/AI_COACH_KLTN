@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
set "AI_COACH_BASE=%~dp0"
set "AI_COACH_REQ=requirements.txt"
if /i "%~1"=="sprint" set "AI_COACH_REQ=requirements-sprint.txt"
if not exist "%AI_COACH_BASE%.venv\Scripts\python.exe" (
    py -3.11 -m venv "%AI_COACH_BASE%.venv"
    if errorlevel 1 exit /b 1
)
"%AI_COACH_BASE%.venv\Scripts\python.exe" -m pip install -r "%AI_COACH_BASE%%AI_COACH_REQ%"
exit /b %errorlevel%

