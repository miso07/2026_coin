@echo off
chcp 65001 >nul
cd /d %~dp0
echo [*] Activating virtual environment...
call venv\Scripts\activate
echo [*] Starting Upbit Golden Hour Scalper...
python main.py
pause
