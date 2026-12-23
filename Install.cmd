@echo off
setlocal
cd /d "%~dp0"
python -E -s install.py
if errorlevel 1 pause
