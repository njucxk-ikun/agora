@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto setup
if not exist "frontend\dist\index.html" goto setup
:launch
".venv\Scripts\python.exe" -X utf8 run.py --open
if errorlevel 1 pause
exit /b
:setup
call setup.cmd
if errorlevel 1 exit /b 1
goto launch
