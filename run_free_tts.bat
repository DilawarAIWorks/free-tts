@echo off
setlocal
title FreeTTS - Local HD Neural Speech Studio
cd /d "%~dp0"

set "HOST=127.0.0.1"
set "PORT=8787"
set "PY_EXE="
set "ENV_DIR="

REM 1. Local virtual environment (.venv or venv inside project folder)
if exist "%~dp0.venv\Scripts\python.exe" (
    set "PY_EXE=%~dp0.venv\Scripts\python.exe"
    set "ENV_DIR=%~dp0.venv"
    goto :found_python
)
if exist "%~dp0venv\Scripts\python.exe" (
    set "PY_EXE=%~dp0venv\Scripts\python.exe"
    set "ENV_DIR=%~dp0venv"
    goto :found_python
)

REM 2. Conda environment named "free-tts"
for %%D in (
    "%USERPROFILE%\.conda\envs\free-tts"
    "%USERPROFILE%\miniconda3\envs\free-tts"
    "%USERPROFILE%\anaconda3\envs\free-tts"
    "%LOCALAPPDATA%\miniconda3\envs\free-tts"
    "%LOCALAPPDATA%\anaconda3\envs\free-tts"
    "C:\ProgramData\miniconda3\envs\free-tts"
    "C:\ProgramData\anaconda3\envs\free-tts"
) do (
    if exist "%%~D\python.exe" (
        set "PY_EXE=%%~D\python.exe"
        set "ENV_DIR=%%~D"
        goto :found_python
    )
)

REM 3. Active Conda environment (if launched from an activated Conda prompt)
if defined CONDA_PREFIX if exist "%CONDA_PREFIX%\python.exe" (
    set "PY_EXE=%CONDA_PREFIX%\python.exe"
    set "ENV_DIR=%CONDA_PREFIX%"
    goto :found_python
)

REM 4. Fallback to system Python on PATH
where python >nul 2>&1
if not errorlevel 1 (
    set "PY_EXE=python"
    goto :found_python
)

echo [ERROR] Could not find a Python environment for FreeTTS.
echo.
echo Please install FreeTTS first using either venv or Conda:
echo   Option A (Python venv):
echo     python -m venv .venv
echo     .venv\Scripts\pip install -r requirements.txt
echo.
echo   Option B (Conda):
echo     conda create -y -n free-tts python=3.11
echo     conda activate free-tts
echo     pip install -r requirements.txt
echo.
pause
exit /b 1

:found_python
if not defined ENV_DIR goto :skip_env_path
set "PATH=%ENV_DIR%;%ENV_DIR%\Library\bin;%ENV_DIR%\Scripts;%PATH%"
:skip_env_path

"%PY_EXE%" -c "import fastapi, uvicorn" >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Required packages are not installed in "%PY_EXE%".
    echo Run: "%PY_EXE%" -m pip install -r requirements.txt
    echo.
    pause
    exit /b 1
)

echo ========================================================
echo   FreeTTS Local Studio  (Adam HD + 300+ Free Voices)
echo   Python: %PY_EXE%
echo   URL:    http://%HOST%:%PORT%
echo   Press Ctrl+C in this window to stop the server.
echo ========================================================
echo.

REM Open browser automatically after short warm-up
start "" cmd /c "timeout /t 2 /nobreak >nul && start http://%HOST%:%PORT%"

"%PY_EXE%" -m uvicorn app.main:app --host %HOST% --port %PORT%
pause
