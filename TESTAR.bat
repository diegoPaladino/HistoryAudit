@echo off
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (set "PY=python") else (set "PY=py -3")
%PY% -m unittest -v test_audit.py > testes.txt 2>&1
 type testes.txt
pause
