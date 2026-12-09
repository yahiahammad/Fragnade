@echo off
rem Double-click to start Fragnade. Close this window to stop it.
cd /d "%~dp0"
python run.py %*
pause
