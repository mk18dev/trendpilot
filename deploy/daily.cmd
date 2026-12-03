@echo off
rem Daily TrendPilot job: collect, then build today's digest and post it to Telegram.
setlocal
cd /d "%~dp0.."
set PY="C:\Users\Notebook\AppData\Local\Python\bin\python.exe"
if not exist "%PY%" set PY=python
%PY% -m trendpilot collect >> data\collect.log 2>&1
%PY% -m trendpilot digest --send >> data\collect.log 2>&1
endlocal
