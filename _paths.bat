@echo off
REM ---------------------------------------------------------------------
REM Helper for the other .bat files - you don't need to run this one.
REM It finds the AI install on this computer and sets:
REM   LC_ROOT    the folder that holds "venv" and "models"
REM   LC_PY      the AI Python
REM   LC_MODELS  the folder with the AI model files
REM Order: 1) python_exe / model_cache_dir in config.yaml, if filled in
REM        2) the folder written in local_path.txt, if that file exists
REM        3) the project folder itself
REM (landcover\settings.py and qgis\landcover_processing.py use the same order.)
REM ---------------------------------------------------------------------
set "LC_ROOT="
set "LC_PY="
set "LC_MODELS="

set "LC_V="
if exist "%~dp0local_path.txt" for /f "usebackq delims=" %%A in ("%~dp0local_path.txt") do if not defined LC_V set "LC_V=%%A"
call :clean
set "LC_ROOT=%LC_V%"
if not defined LC_ROOT set "LC_ROOT=%~dp0."
for %%A in ("%LC_ROOT%") do set "LC_ROOT=%%~fA"

set "LC_V="
for /f "usebackq tokens=1,* delims=:" %%A in (`findstr /b /c:"python_exe:" "%~dp0config.yaml"`) do set "LC_V=%%B"
call :nocomment
call :clean
set "LC_PY=%LC_V%"
if not defined LC_PY set "LC_PY=%LC_ROOT%\venv\Scripts\python.exe"

set "LC_V="
for /f "usebackq tokens=1,* delims=:" %%A in (`findstr /b /c:"model_cache_dir:" "%~dp0config.yaml"`) do set "LC_V=%%B"
call :nocomment
call :clean
set "LC_MODELS=%LC_V%"
if not defined LC_MODELS set "LC_MODELS=%LC_ROOT%\models"
set "LC_V="
exit /b 0

:nocomment
REM cut off a "# note" at the end of a config.yaml line
if defined LC_V set "LC_V=%LC_V:"=%"
if defined LC_V for /f "tokens=1 delims=#" %%A in ("%LC_V%") do set "LC_V=%%A"
exit /b 0

:clean
REM remove quotes, spaces at both ends and a last "\"; use "\" instead of "/"
if defined LC_V set "LC_V=%LC_V:"=%"
if defined LC_V set "LC_V=%LC_V:/=\%"
:clean_loop
if not defined LC_V exit /b 0
if "%LC_V:~0,1%"==" " set "LC_V=%LC_V:~1%" & goto clean_loop
if "%LC_V:~-1%"==" " set "LC_V=%LC_V:~0,-1%" & goto clean_loop
if "%LC_V:~-1%"=="\" set "LC_V=%LC_V:~0,-1%\." & exit /b 0
exit /b 0
