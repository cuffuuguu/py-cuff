@echo off
setlocal
cd /d "%~dp0"
python -E -s tui.py
if errorlevel 1 pause
