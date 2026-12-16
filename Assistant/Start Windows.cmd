@echo off
setlocal
cd /d "%~dp0"
if not exist "..\Python\python.exe" (
 echo Extract the full project ZIP before starting the assistant.
 pause
 exit /b 1
)
"..\Python\python.exe" -B "launch.py" %*
if errorlevel 1 pause
