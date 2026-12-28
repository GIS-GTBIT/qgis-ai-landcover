@echo off
REM Runs classify.py with the AI Python environment (no need to activate anything).
REM Usage:  .\classify.bat samples\sample.jpg.jpeg --prompt "road, waterbody, forest" --method classic
set HF_HUB_DISABLE_SYMLINKS_WARNING=1
"D:\qgis-ai-landcover\venv\Scripts\python.exe" -W ignore "%~dp0classify.py" %*
