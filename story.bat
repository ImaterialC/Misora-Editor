@echo off
setlocal
pushd "%~dp0" || exit /b 1
py -3.12 -B -m core.story_workflow %*
set "result=%errorlevel%"
popd
exit /b %result%
