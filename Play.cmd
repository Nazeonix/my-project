@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" python -m venv .venv
".venv\Scripts\python.exe" -c "import pygame" >nul 2>&1 || ".venv\Scripts\python.exe" -m pip install -r requirements.txt
".venv\Scripts\python.exe" game.py
if errorlevel 1 pause
