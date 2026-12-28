@echo off
REM One-click check that the tool is installed and working (takes about 1 minute).
REM Double-click this file, or run  .\self_check.bat  in a terminal in this folder.
setlocal
cd /d "%~dp0"
set PY=D:\qgis-ai-landcover\venv\Scripts\python.exe
set HF_HUB_DISABLE_SYMLINKS_WARNING=1
set FAIL=0

echo.
echo [1/5] Python environment ...
if exist "%PY%" (echo       OK  %PY%) else (echo       FAIL  not found: %PY%  - run setup_env.bat & set FAIL=1 & goto :end)

echo [2/5] Libraries (torch, rasterio, samgeo, ...) ...
"%PY%" -W ignore -c "import torch, rasterio, geopandas, cv2, yaml, matplotlib, transformers, samgeo.text_sam; assert transformers.__version__.startswith('4'), 'transformers must be 4.x'; print('      OK  torch', torch.__version__, '| transformers', transformers.__version__)" 2>nul || (echo       FAIL  a library is missing or wrong - run setup_env.bat & set FAIL=1)

echo [3/5] AI model files ...
if exist "D:\qgis-ai-landcover\models\huggingface" (echo       OK  D:\qgis-ai-landcover\models\huggingface) else (echo       NOTE  not downloaded yet - they download on the first AI run)

echo [4/5] Plain-English understanding (16 test sentences) ...
"%PY%" -W ignore tests\test_nl.py > "%TEMP%\lc_nltest.txt" 2>&1 && (findstr /c:"passed" "%TEMP%\lc_nltest.txt") || (type "%TEMP%\lc_nltest.txt" & set FAIL=1)

echo [5/5] Full classification of the sample image (classic method) ...
"%PY%" -W ignore classify.py samples\sample.jpg.jpeg --prompt "road, waterbody, forest" --method classic --out outputs\self_check > "%TEMP%\lc_run.txt" 2>&1
if exist outputs\self_check\sample_classified.tif if exist outputs\self_check\sample_landcover.gpkg if exist outputs\self_check\sample_preview.png if exist outputs\self_check\sample_areas.csv (
    echo       OK  all 4 output files made in outputs\self_check
    findstr /r /c:"^ *[0-9]  [a-z]" "%TEMP%\lc_run.txt"
) else (
    echo       FAIL  classification did not finish:
    type "%TEMP%\lc_run.txt"
    set FAIL=1
)

:end
echo.
if %FAIL%==0 (echo ALL CHECKS PASSED) else (echo SOME CHECKS FAILED - see the messages above)
echo.
pause
