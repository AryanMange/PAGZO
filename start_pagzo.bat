@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3.12 -m venv .venv || goto end
  .venv\Scripts\python.exe -m pip install -r requirements.txt || goto end
)
start "" cmd /c "timeout /t 25 >nul & start http://127.0.0.1:8000"
.venv\Scripts\python.exe -m uvicorn app:app
:end
pause
