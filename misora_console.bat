@echo off
setlocal
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
cd /d "%~dp0"
title Misora Editor — Console Diagnostics

rem Console-attached fallback: stdout/stderr remain available for live diagnostics.
py -3.12 -c "import sys" >nul 2>&1
if not errorlevel 1 (
    py -3.12 "%~dp0misora.py" --console %*
    goto :check_error
)
for %%V in (3.13 3.11 3.14) do (
    py -%%V -c "import sys" >nul 2>&1
    if not errorlevel 1 (
        py -%%V "%~dp0misora.py" --console %*
        goto :check_error
    )
)
where python >nul 2>&1
if not errorlevel 1 (
    python "%~dp0misora.py" --console %*
    goto :check_error
)
echo [ERROR] Python was not found. Install Python 3.12 and retry.
pause
goto :end
:check_error
if errorlevel 1 (
    echo.
    echo [ERROR] Misora exited with error code %ERRORLEVEL%.
    pause
)
:end
endlocal
