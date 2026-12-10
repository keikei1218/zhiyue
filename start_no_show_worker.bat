@echo off
setlocal EnableDelayedExpansion
rem ============================================================
rem  ZhiYue - Start NO_SHOW worker (independent process)
rem  Does NOT touch FastAPI/uvicorn. Refuses duplicate worker.
rem ============================================================

set "PROJECT_ROOT=%~dp0"
set "BACKEND_DIR=%PROJECT_ROOT%backend"
set "PYTHON=%BACKEND_DIR%\.venv\Scripts\python.exe"
set "SCRIPT=%BACKEND_DIR%\scripts\run_no_show_worker.py"
set "PID_HELPER=%BACKEND_DIR%\find_no_show_worker_pid.py"
set "PID_FILE=%BACKEND_DIR%\.no_show_pids.txt"
set "LOG_DIR=%BACKEND_DIR%\logs"

echo.
echo ============================================================
echo   ZhiYue NO_SHOW Worker Launcher
echo ============================================================
echo   Backend : %BACKEND_DIR%
echo ============================================================
echo.

if not exist "%PYTHON%" (
    echo [ERROR] Python not found: %PYTHON%
    pause
    exit /b 1
)
if not exist "%SCRIPT%" (
    echo [ERROR] Worker entry not found: %SCRIPT%
    pause
    exit /b 1
)

rem ---- 1. Validate config + MySQL with a read-only dry run ----
echo [1/3] Checking worker config and MySQL connection (dry run) ...
"%PYTHON%" "%SCRIPT%" --dry-run >nul 2>&1
if errorlevel 1 goto config_fail
echo        Config and MySQL OK.
goto config_ok

:config_fail
echo [FAIL] Worker config / MySQL check failed. Run manually:
echo        "%PYTHON%" "%SCRIPT%" --dry-run
pause
exit /b 1

:config_ok

rem ---- 2. Refuse duplicate worker ----
echo [2/3] Checking for an already running worker ...
"%PYTHON%" "%PID_HELPER%" > "%PID_FILE%" 2>nul
set "FOUND=0"
for /f "usebackq delims=" %%p in ("%PID_FILE%") do (
    if not "%%p"=="" set "FOUND=1"
)
if "%FOUND%"=="1" (
    echo [INFO] A NO_SHOW worker is already running. No duplicate started.
    del "%PID_FILE%" >nul 2>&1
    pause
    exit /b 0
)
del "%PID_FILE%" >nul 2>&1

rem ---- 3. Start as a detached independent process ----
echo [3/3] Starting NO_SHOW worker as a detached process ...
if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"

"%PYTHON%" "%BACKEND_DIR%\launch_no_show_worker.py"
if errorlevel 1 goto launch_fail

echo.
echo [SUCCESS] NO_SHOW worker started. It survives the launcher window closing.
echo   Status : powershell -ExecutionPolicy Bypass -File "%PROJECT_ROOT%check_no_show_worker.ps1"
echo   Stop   : "%PROJECT_ROOT%stop_no_show_worker.bat"
echo   Log    : %LOG_DIR%\no_show_worker.log
echo   FastAPI is NOT affected. Stopping the worker does not stop uvicorn.
echo.
pause
exit /b 0

:launch_fail
echo [FAIL] Worker launcher failed. Check %LOG_DIR%\no_show_worker_console.log
pause
exit /b 1
endlocal
