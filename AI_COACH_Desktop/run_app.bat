@echo off
setlocal
chcp 65001 >nul
set "AI_COACH_BASE=%~dp0"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
if exist "%AI_COACH_BASE%.venv\Scripts\python.exe" (
    "%AI_COACH_BASE%.venv\Scripts\python.exe" "%AI_COACH_BASE%main.py" %*
) else if exist "%AI_COACH_BASE%..\.venv\Scripts\python.exe" (
    "%AI_COACH_BASE%..\.venv\Scripts\python.exe" "%AI_COACH_BASE%main.py" %*
) else (
    py -3.11 "%AI_COACH_BASE%main.py" %*
)
exit /b %errorlevel%

