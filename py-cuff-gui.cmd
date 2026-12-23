@echo off
setlocal
python -E -s "%~dp0launcher.py" gui %*
if errorlevel 1 pause
