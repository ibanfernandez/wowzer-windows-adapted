@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
    py -3 -m venv .venv || goto :error
)
.venv\Scripts\python.exe -c "import cv2, mss, numpy, pyautogui" 2>nul || .venv\Scripts\python.exe -m pip install -r requirements.txt || goto :error
.venv\Scripts\python.exe src\wowzer.py
goto :eof
:error
echo Could not prepare Python. Install it from https://www.python.org/downloads/
pause