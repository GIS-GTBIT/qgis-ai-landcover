@echo off
REM Runs classify.py with the AI Python environment (no need to activate anything).
REM Usage:  .\classify.bat samples\sample.jpg.jpeg --prompt "road, waterbody, forest"
setlocal
call "%~dp0_paths.bat"
if not exist "%LC_PY%" goto :nopython
set HF_HUB_DISABLE_SYMLINKS_WARNING=1
"%LC_PY%" -W ignore "%~dp0classify.py" %*
exit /b %ERRORLEVEL%

:nopython
echo AI Python not found: "%LC_PY%"
echo Run setup_env.bat, or write the folder of your AI install in local_path.txt (see README.md).
exit /b 1
