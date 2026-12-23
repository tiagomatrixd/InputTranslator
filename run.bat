@echo off
cd /d "%~dp0"
set "PY=python"
set "PYW=pythonw"
if exist ".venv\Scripts\python.exe" (
    set "PY=.venv\Scripts\python.exe"
    set "PYW=.venv\Scripts\pythonw.exe"
)
if "%1"=="--debug" (
    "%PY%" main.py
) else (
    start "" "%PYW%" main.py
)
