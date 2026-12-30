@echo off
REM Plain-English interface. Examples:
REM   .\ask.bat "find roads and trees in satellite.png on my desktop"
REM   .\ask.bat            (chat mode - type requests one after another)
setlocal
call "%~dp0_paths.bat"
if not exist "%LC_PY%" goto :nopython
set HF_HUB_DISABLE_SYMLINKS_WARNING=1
"%LC_PY%" -W ignore "%~dp0ask.py" %*
exit /b %ERRORLEVEL%

:nopython
echo AI Python not found: "%LC_PY%"
echo Run setup_env.bat, or write the folder of your AI install in local_path.txt (see README.md).
exit /b 1
