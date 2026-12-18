@echo off
cd /d "%~dp0"
title Cord Motion
".venv\Scripts\python.exe" motion.py %*
if errorlevel 1 pause
