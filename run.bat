@echo off
cd /d "%~dp0"

python -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>&1
if errorlevel 1 (
    echo Python 3.12 or newer was not found.
    echo Install it from python.org and tick "Add python.exe to PATH".
    pause
    exit /b 1
)

echo Checking libraries. The first run needs internet and takes a few minutes.
python -m pip install -q -r requirements.txt
if errorlevel 1 (
    echo Library installation failed. Read the message above.
    pause
    exit /b 1
)

echo Starting the app. Keep this window open. Press Ctrl+C to stop.
python -m streamlit run app.py
pause
