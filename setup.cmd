@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" python -m venv .venv
".venv\Scripts\python.exe" -m pip install -r requirements.lock || goto failed
call npm.cmd --prefix frontend ci --no-fund --no-audit || goto failed
call npm.cmd --prefix frontend run build || goto failed
exit /b 0
:failed
echo Setup failed
pause
exit /b 1
