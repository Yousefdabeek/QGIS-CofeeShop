@echo off
setlocal
cd /d "%~dp0"
if exist "Runtime\python.exe" (
    "Runtime\python.exe" -X utf8 -B "Planning\web.py" --open
) else if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -X utf8 -B "Planning\web.py" --open
) else (
    where py >nul 2>nul
    if errorlevel 1 (
        echo Python 3.12 is required for this source-only copy. See DEMO.md.
        pause
        exit /b 1
    )
    py -3.12 -X utf8 -B "Planning\web.py" --open
)
if errorlevel 1 pause
