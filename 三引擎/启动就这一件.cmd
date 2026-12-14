@echo off
setlocal
cd /d "%~dp0.."
".venv\Scripts\python.exe" -B "%~dp0launch.py"
if errorlevel 1 pause
