@echo off
REM Opens the Land Cover Tool window: photo, location, GeoTIFF. Just double-click this file.
setlocal
title Land Cover Tool
call "%~dp0_paths.bat"
if not exist "%LC_PY%" goto :nopython
"%LC_PY%" -W ignore "%~dp0one_tool.py" %*
if errorlevel 1 pause
exit /b %ERRORLEVEL%

:nopython
echo AI Python not found: "%LC_PY%"
echo Run setup_env.bat, or write the folder of your AI install in local_path.txt (see README.md).
pause
exit /b 1
