@echo off
setlocal EnableDelayedExpansion
rem ============================================================
rem  ZhiYue - Stop NO_SHOW worker only (never stops FastAPI)
rem ============================================================

set "PROJECT_ROOT=%~dp0"
set "BACKEND_DIR=%PROJECT_ROOT%backend"
set "PYTHON=%BACKEND_DIR%\.venv\Scripts\python.exe"
set "PID_HELPER=%BACKEND_DIR%\find_no_show_worker_pid.py"
set "PID_FILE=%BACKEND_DIR%\.no_show_pids.txt"

echo.
echo ============================================================
echo   ZhiYue NO_SHOW Worker Stopper
echo ============================================================
echo.

if not exist "%PYTHON%" (
    echo [ERROR] Python not found: %PYTHON%
    pause
    exit /b 1
)

"%PYTHON%" "%PID_HELPER%" > "%PID_FILE%" 2>nul

set "STOPPED=0"
for /f "usebackq delims=" %%p in ("%PID_FILE%") do (
    set "FOUND_PID=%%p"
    if not "!FOUND_PID!"=="" (
        echo Found NO_SHOW worker PID=!FOUND_PID!, stopping ...
        taskkill /PID !FOUND_PID! /T /F >nul 2>&1
        set "STOPPED=1"
    )
)

if "%STOPPED%"=="0" (
    echo [INFO] No NO_SHOW worker process found. Nothing to stop.
) else (
    "%PYTHON%" "%BACKEND_DIR%\mark_no_show_worker_stopped.py" >nul 2>&1
    echo [DONE] NO_SHOW worker stopped. FastAPI / uvicorn is untouched.
    echo        Status file marked as stopped. Committed NO_SHOW settlements are intact.
)

del "%PID_FILE%" >nul 2>&1
echo.
pause
endlocal
