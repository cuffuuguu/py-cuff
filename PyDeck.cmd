@echo off
setlocal
cd /d "%~dp0"
python -E -s pydeck.py
if errorlevel 1 pause
