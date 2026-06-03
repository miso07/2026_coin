@echo off
chcp 65001 >nul
cd /d %~dp0
echo [*] gemini Activating virtual environment...
call venv\Scripts\activate
echo [*] geminiStarting Upbit Golden Hour Scalper...
python main.py
pause
