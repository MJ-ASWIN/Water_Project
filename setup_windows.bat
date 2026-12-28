@echo off
REM Creates a virtual environment and installs dependencies (Windows).
py -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
echo.
echo Done. Activate later with:  .venv\Scripts\activate
