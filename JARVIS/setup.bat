@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
title JARVIS Full Auto Setup

echo.
echo ========================================
echo   JARVIS AI Assistant
echo   Full Auto Setup + Start
echo ========================================
echo.

set "PY="
set "PY_CMD="

REM --- Find existing Python 3.10+ ---
where python >nul 2>&1
if not errorlevel 1 (
    for /f "delims=" %%i in ('where python 2^>nul') do (
        if not defined PY (
            "%%i" -c "import sys; raise SystemExit(0 if sys.version_info>=(3,10) else 1)" 2>nul
            if not errorlevel 1 set "PY=%%i"
        )
    )
)

if not defined PY (
    where py >nul 2>&1
    if not errorlevel 1 (
        py -3 -c "import sys; raise SystemExit(0 if sys.version_info>=(3,10) else 1)" 2>nul
        if not errorlevel 1 (
            set "PY=py"
            set "PY_CMD=py -3"
        )
    )
)

if defined PY (
    if not defined PY_CMD set "PY_CMD=!PY!"
    echo [OK] Python found:
    !PY_CMD! --version
    echo.
    goto HAVE_PYTHON
)

echo [!] Python not found. Installing automatically...
echo.

where winget >nul 2>&1
if not errorlevel 1 (
    echo [..] Installing Python 3.12 via winget...
    winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements --silent
    if not errorlevel 1 (
        echo [OK] Python installed via winget.
        call :REFRESH_PATH
        goto FIND_AFTER_INSTALL
    )
    echo [!] winget failed, trying direct download...
)

set "PY_VER=3.12.8"
set "PY_URL=https://www.python.org/ftp/python/!PY_VER!/python-!PY_VER!-amd64.exe"
set "PY_INSTALLER=%TEMP%\jarvis_python_setup.exe"

echo [..] Downloading Python !PY_VER! ...
echo     !PY_URL!
echo.

if exist "!PY_INSTALLER!" del /f /q "!PY_INSTALLER!" >nul 2>&1

where curl >nul 2>&1
if not errorlevel 1 (
    curl -L --retry 3 --retry-delay 2 -o "!PY_INSTALLER!" "!PY_URL!"
) else (
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-WebRequest -Uri '!PY_URL!' -OutFile '!PY_INSTALLER!' -UseBasicParsing"
)

if not exist "!PY_INSTALLER!" (
    echo [ERROR] Download failed.
    echo         Install Python manually from:
    echo         https://www.python.org/downloads/
    echo         Enable "Add python.exe to PATH" during install.
    echo.
    pause
    exit /b 1
)

echo [..] Running silent install (1-2 minutes)...
"!PY_INSTALLER!" /quiet InstallAllUsers=0 PrependPath=1 Include_test=0 Include_launcher=1 SimpleInstall=1
set "INST_ERR=!errorlevel!"
del /f /q "!PY_INSTALLER!" >nul 2>&1

if not "!INST_ERR!"=="0" (
    echo [ERROR] Python install failed code=!INST_ERR!
    echo         Install manually then run setup.bat again.
    echo         https://www.python.org/downloads/
    pause
    exit /b 1
)

echo [OK] Python install finished.
call :REFRESH_PATH

:FIND_AFTER_INSTALL
set "PY="
set "PY_CMD="

if exist "%LocalAppData%\Programs\Python\Python312\python.exe" set "PY=%LocalAppData%\Programs\Python\Python312\python.exe"
if not defined PY if exist "%LocalAppData%\Programs\Python\Python313\python.exe" set "PY=%LocalAppData%\Programs\Python\Python313\python.exe"
if not defined PY if exist "%LocalAppData%\Programs\Python\Python311\python.exe" set "PY=%LocalAppData%\Programs\Python\Python311\python.exe"
if not defined PY if exist "%ProgramFiles%\Python312\python.exe" set "PY=%ProgramFiles%\Python312\python.exe"

if not defined PY (
    where python >nul 2>&1
    if not errorlevel 1 (
        for /f "delims=" %%i in ('where python 2^>nul') do (
            if not defined PY set "PY=%%i"
        )
    )
)

if not defined PY (
    where py >nul 2>&1
    if not errorlevel 1 (
        set "PY=py"
        set "PY_CMD=py -3"
    )
)

if not defined PY (
    echo [ERROR] Python still not found after install.
    echo         Restart PC, then run setup.bat again.
    pause
    exit /b 1
)

if not defined PY_CMD set "PY_CMD=!PY!"
echo [OK] Python:
!PY_CMD! --version
echo.

:HAVE_PYTHON
if not defined PY_CMD set "PY_CMD=!PY!"

REM --- venv ---
if not exist "venv\Scripts\python.exe" (
    echo [..] Creating virtual environment...
    !PY_CMD! -m venv venv
    if errorlevel 1 (
        echo [ERROR] venv creation failed.
        echo         Restart PC and try setup.bat again.
        pause
        exit /b 1
    )
    echo [OK] venv created.
) else (
    echo [OK] venv already exists.
)

set "VENV_PY=%~dp0venv\Scripts\python.exe"
set "VENV_PIP=%~dp0venv\Scripts\pip.exe"

if not exist "!VENV_PY!" (
    echo [ERROR] venv\Scripts\python.exe missing.
    pause
    exit /b 1
)

REM --- packages ---
echo.
echo [..] Installing dependencies (first time may take 2-5 min)...
echo     Keep internet ON.
echo.

"!VENV_PY!" -m pip install --upgrade pip --quiet
"!VENV_PIP!" install --prefer-binary -r requirements.txt
set "PIP_ERR=!errorlevel!"
if not "!PIP_ERR!"=="0" (
    echo.
    echo [WARNING] Some packages failed. Trying core packages only...
    "!VENV_PIP!" install --prefer-binary python-dotenv groq ollama google-genai PyAudio sounddevice soundfile pygame edge-tts pyttsx3 SpeechRecognition psutil pywin32 PySide6 requests selenium numpy beautifulsoup4
    if errorlevel 1 (
        echo [WARNING] Core install had issues. JARVIS may still start with limited features.
    ) else (
        echo [OK] Core packages installed.
    )
) else (
    echo [OK] Packages installed.
)
echo.

if not exist "logs" mkdir logs
if not exist "data" mkdir data

REM --- .env ---
set "NEED_KEYS=0"
if not exist ".env" (
    if exist ".env.example" (
        copy ".env.example" ".env" >nul
        echo [OK] .env created from example.
        set "NEED_KEYS=1"
    ) else (
        echo [ERROR] .env.example not found.
        pause
        exit /b 1
    )
) else (
    echo [OK] .env exists.
)

findstr /R /C:"^GROQ_API_KEY=$" /C:"^GROQ_API_KEY= *$" ".env" >nul 2>&1 && set "NEED_KEYS=1"
findstr /C:"GROQ_API_KEY=your" ".env" >nul 2>&1 && set "NEED_KEYS=1"
findstr /C:"GROQ_API_KEY=gsk_xxxx" ".env" >nul 2>&1 && set "NEED_KEYS=1"

if "!NEED_KEYS!"=="1" (
    echo.
    echo ========================================
    echo   API KEYS REQUIRED
    echo ========================================
    echo.
    echo Opening .env in Notepad...
    echo.
    echo Put at least these lines, then Save and Close:
    echo   GROQ_API_KEY=your_key_here
    echo   GEMINI_API_KEY=your_key_here
    echo.
    echo Get free keys:
    echo   Groq   - https://console.groq.com/keys
    echo   Gemini - https://aistudio.google.com/apikey
    echo.
    start "" /wait notepad ".env"
    echo.
    echo [OK] Continuing...
    echo.
)

REM --- Start JARVIS ---
echo ========================================
echo   Starting JARVIS...
echo   Stop: Ctrl+C or close this window
echo ========================================
echo.

"!VENV_PY!" main.py
set "EXITCODE=!ERRORLEVEL!"

echo.
if not "!EXITCODE!"=="0" (
    echo [ERROR] JARVIS exited with code !EXITCODE!
    echo         Check logs\jarvis.log
) else (
    echo JARVIS stopped.
)
echo.
pause
endlocal
exit /b 0

:REFRESH_PATH
set "PATH=%LocalAppData%\Programs\Python\Python312;%LocalAppData%\Programs\Python\Python312\Scripts;%LocalAppData%\Programs\Python\Python313;%LocalAppData%\Programs\Python\Python313\Scripts;%LocalAppData%\Programs\Python\Python311;%LocalAppData%\Programs\Python\Python311\Scripts;%ProgramFiles%\Python312;%ProgramFiles%\Python312\Scripts;%PATH%"
for /f "tokens=2*" %%A in ('reg query "HKCU\Environment" /v Path 2^>nul') do set "USER_PATH=%%B"
for /f "tokens=2*" %%A in ('reg query "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Environment" /v Path 2^>nul') do set "SYS_PATH=%%B"
if defined USER_PATH set "PATH=!USER_PATH!;!PATH!"
if defined SYS_PATH set "PATH=!SYS_PATH!;!PATH!"
goto :eof
