@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title JARVIS AI Assistant

echo.
echo ========================================
echo   JARVIS AI Assistant
echo ========================================
echo.

if not exist "venv\Scripts\python.exe" (
    echo [!] First run - starting full setup...
    echo.
    call "%~dp0setup.bat"
    exit /b %ERRORLEVEL%
)

if not exist ".env" (
    if exist ".env.example" copy ".env.example" ".env" >nul
)
if not exist "logs" mkdir logs
if not exist "data" mkdir data

echo Starting JARVIS...
echo Stop: Ctrl+C
echo.

"%~dp0venv\Scripts\python.exe" main.py
if errorlevel 1 (
    echo.
    echo [ERROR] Something went wrong. See logs\jarvis.log
    echo         Or run setup.bat again.
    pause
)
endlocal
