@echo off
REM Plain-English interface. Examples:
REM   .\ask.bat "find roads and trees in satellite.png on my desktop, fast"
REM   .\ask.bat            (chat mode - type requests one after another)
set HF_HUB_DISABLE_SYMLINKS_WARNING=1
"D:\qgis-ai-landcover\venv\Scripts\python.exe" -W ignore "%~dp0ask.py" %*
