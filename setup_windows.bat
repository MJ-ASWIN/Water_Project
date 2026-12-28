@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -m venv .venv
    if errorlevel 1 exit /b 1
)
".venv\Scripts\python.exe" -m pip install --no-cache-dir -r requirements-portable.txt
if errorlevel 1 exit /b 1
echo Ready. Run .venv\Scripts\python.exe -B src\web_app.py
echo Add --port COM4 (or the actual port) only when ESP32 is connected.
