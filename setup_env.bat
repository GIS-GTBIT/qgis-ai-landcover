@echo off
REM One-time setup (already done for you). Re-run only if the D:\qgis-ai-landcover folder is deleted.
REM Needs "uv" (install once with:  winget install astral-sh.uv )
setlocal
set ROOT=D:\qgis-ai-landcover
set UV_CACHE_DIR=%ROOT%\uv-cache
set UV_PYTHON_INSTALL_DIR=%ROOT%\python
set UV_LINK_MODE=copy
if not exist %ROOT% mkdir %ROOT%
set UV=uv
if exist %ROOT%\uv.exe set UV=%ROOT%\uv.exe
%UV% venv --python 3.12 %ROOT%\venv || goto :err
%UV% pip install --python %ROOT%\venv\Scripts\python.exe torch==2.15.0 torchvision==0.29.2 --index-url https://download.pytorch.org/whl/cpu || goto :err
%UV% pip install --python %ROOT%\venv\Scripts\python.exe -r "%~dp0requirements.txt" --extra-index-url https://download.pytorch.org/whl/cpu --index-strategy unsafe-best-match || goto :err
echo.
echo Setup finished. Python is at %ROOT%\venv\Scripts\python.exe
goto :eof
:err
echo Setup FAILED - see the messages above.
exit /b 1
