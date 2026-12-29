@echo off
setlocal
chcp 65001 >nul 2>&1
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
pushd "%~dp0" || exit /b 1
py -3.12 -B -W error::SyntaxWarning -m core.story_workflow %*
set "result=%errorlevel%"
if "%~1"=="" if not "%result%"=="0" pause
popd
exit /b %result%
