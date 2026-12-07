@echo off
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (set "PY=python") else (set "PY=py -3")
%PY% -c "import tkinter, playwright, bs4" >nul 2>&1
if errorlevel 1 (
  echo Dependencias ausentes. Execute INSTALAR.bat primeiro.
  pause
  exit /b 1
)
%PY% app.py
if errorlevel 1 pause
