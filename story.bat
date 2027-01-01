@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "oldcp="
for /f "tokens=2 delims=:" %%C in ('chcp') do for /f %%P in ("%%C") do set "oldcp=%%P"
if defined oldcp chcp 65001 >nul 2>&1
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "runner=py -3.12"
py -3.12 -B -c "import sys; sys.exit(sys.version_info[:2] != (3,12))" >nul 2>&1
if not errorlevel 1 goto launch
set "runner=python"
python -B -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>&1
if not errorlevel 1 goto launch
set "result=%errorlevel%"
echo Python 3.11 or newer is required. 1>&2
goto finish
:launch
%runner% -B -W error::SyntaxWarning -m core.story_workflow %*
set "result=%errorlevel%"
:finish
if defined oldcp chcp %oldcp% >nul 2>&1
if "%~1"=="" if not "%result%"=="0" pause
popd
exit /b %result%
