@echo off
setlocal
cd /d "%~dp0"
title Misora Editor

rem Default GUI launch is windowless. Console diagnostics live in misora_console.bat.
pyw -3.12 -c "import sys" >nul 2>&1
if not errorlevel 1 (
    start "" pyw -3.12 "%~dp0misora.py" %*
    goto :end
)

rem Versioned pythonw fallbacks; keep Python 3.12 as the preferred runtime.
for %%V in (3.13 3.11 3.14) do (
    pyw -%%V -c "import sys" >nul 2>&1
    if not errorlevel 1 (
        start "" pyw -%%V "%~dp0misora.py" %*
        goto :end
    )
)
where pythonw >nul 2>&1
if not errorlevel 1 (
    start "" pythonw "%~dp0misora.py" %*
    goto :end
)
echo [ERROR] No windowless Python interpreter was found.
echo Install Python 3.12 with the Windows Python Launcher, or use misora_console.bat.
pause
:end
endlocal
