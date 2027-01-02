@echo off
REM Gives a photo its place on the map. Uses the AI Python environment (no need to activate anything).
REM Usage:  .\georeference.bat samples\campus_photo.jpg --points samples\campus_photo_points.csv
setlocal
call "%~dp0_paths.bat"
if not exist "%LC_PY%" goto :nopython
"%LC_PY%" -W ignore "%~dp0georeference.py" %*
exit /b %ERRORLEVEL%

:nopython
echo AI Python not found: "%LC_PY%"
echo Run setup_env.bat, or write the folder of your AI install in local_path.txt (see README.md).
exit /b 1
