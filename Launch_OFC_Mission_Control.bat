@echo off
setlocal
REM Launch self-contained OFC Supervisor (manages Mission Control v2.4 + NetBoot 67/69; focuses window if already running)
set "SCRIPT_DIR=%~dp0live_session"
set "PYW="

if exist "%LOCALAPPDATA%\Python\bin\pythonw.exe" (
    set "PYW=%LOCALAPPDATA%\Python\bin\pythonw.exe"
)

if not defined PYW (
    for /f "delims=" %%I in ('where pythonw.exe 2^>nul') do (
        echo %%I | findstr /I "WindowsApps" >nul
        if errorlevel 1 (
            if not defined PYW set "PYW=%%I"
        )
    )
)

if not defined PYW (
    for /f "delims=" %%I in ('where python.exe 2^>nul') do (
        echo %%I | findstr /I "WindowsApps" >nul
        if errorlevel 1 (
            if not defined PYW (
                if exist "%%~dpIpythonw.exe" (
                    set "PYW=%%~dpIpythonw.exe"
                ) else (
                    set "PYW=%%I"
                )
            )
        )
    )
)

if not defined PYW (
    echo [ERROR] Could not locate a real pythonw.exe outside WindowsApps!
    echo Please install Python or check %LOCALAPPDATA%\Python\bin\pythonw.exe
    pause
    exit /b 1
)

start "" "%PYW%" "%SCRIPT_DIR%\ofc_supervisor.py" %*
exit /b 0
