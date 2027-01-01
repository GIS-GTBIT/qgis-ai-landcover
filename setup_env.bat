@echo off
REM One-time setup: installs the AI Python environment (about 2 GB, takes about 15 minutes).
REM It goes into the project folder, or into the folder written in local_path.txt.
REM Needs "uv" (install once with:  winget install astral-sh.uv )
REM It never replaces an install that already exists.
setlocal
call "%~dp0_paths.bat"
if exist "%LC_ROOT%\venv" goto :exists
if exist "%LC_PY%" goto :exists
set "UV_CACHE_DIR=%LC_ROOT%\uv-cache"
set "UV_PYTHON_INSTALL_DIR=%LC_ROOT%\python"
set UV_LINK_MODE=copy
if not exist "%LC_ROOT%" mkdir "%LC_ROOT%"
set "UV=uv"
if exist "%LC_ROOT%\uv.exe" set "UV=%LC_ROOT%\uv.exe"
set "NEWPY=%LC_ROOT%\venv\Scripts\python.exe"
echo Installing into: "%LC_ROOT%"
"%UV%" venv --python 3.12 "%LC_ROOT%\venv" || goto :err
"%UV%" pip install --python "%NEWPY%" torch==2.15.0 torchvision==0.29.2 --index-url https://download.pytorch.org/whl/cpu || goto :err
"%UV%" pip install --python "%NEWPY%" -r "%~dp0requirements.txt" --extra-index-url https://download.pytorch.org/whl/cpu --index-strategy unsafe-best-match || goto :err
echo.
echo Setup finished. Python is at "%NEWPY%"
pause
exit /b 0

:exists
echo An AI install already exists, so nothing was changed:
echo   folder: "%LC_ROOT%"
echo   Python: "%LC_PY%"
echo To check that it works, run self_check.bat.
echo To install again from zero, first rename the old "venv" folder yourself.
pause
exit /b 1

:err
echo.
echo Setup FAILED - see the messages above.
echo If it says 'uv' is not recognized, install it with:  winget install astral-sh.uv
echo then open a new window and try again.
echo If a half-finished "venv" folder is left in "%LC_ROOT%", rename or remove it first.
pause
exit /b 1
