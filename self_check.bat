@echo off
REM One-click check that the tool is installed and working (takes about 1 minute).
REM Double-click this file, or run  .\self_check.bat  in a terminal in this folder.
setlocal
cd /d "%~dp0"
call "%~dp0_paths.bat"
set HF_HUB_DISABLE_SYMLINKS_WARNING=1
set FAIL=0

echo.
echo [1/10] Python environment ...
if not exist "%LC_PY%" goto :nopython
echo       OK  "%LC_PY%"

echo [2/10] Libraries (torch, rasterio, samgeo, ...) ...
"%LC_PY%" -W ignore -c "import torch, rasterio, geopandas, cv2, yaml, matplotlib, transformers, samgeo.text_sam; assert transformers.__version__.startswith('4'), 'transformers must be 4.x'; print('      OK  torch', torch.__version__, '| transformers', transformers.__version__)" 2>nul || (echo       FAIL  a library is missing or wrong - see Troubleshooting in TESTING.md & set FAIL=1)

echo [3/10] AI model files ...
if exist "%LC_MODELS%\huggingface" (echo       OK  "%LC_MODELS%\huggingface") else (echo       NOTE  not downloaded yet - they download on the first AI run)

echo [4/10] Plain-English understanding (16 test sentences) ...
"%LC_PY%" -W ignore tests\test_nl.py > "%TEMP%\lc_nltest.txt" 2>&1 && (findstr /c:"passed" "%TEMP%\lc_nltest.txt") || (type "%TEMP%\lc_nltest.txt" & set FAIL=1)

echo [5/10] Clean shapes: no tiny pieces, no broken polygons ...
"%LC_PY%" -W ignore tests\test_postprocess.py > "%TEMP%\lc_pptest.txt" 2>&1 && (findstr /c:"passed" "%TEMP%\lc_pptest.txt") || (type "%TEMP%\lc_pptest.txt" & set FAIL=1)

echo [6/10] Tile experiments and hybrid water ...
"%LC_PY%" -W ignore tests\test_tile_edge_experiments.py || (echo       FAIL  tile experiments & set FAIL=1)

echo [7/10] Legacy and even tile geometry ...
"%LC_PY%" -W ignore tests\test_tiling.py || (echo       FAIL  tile geometry & set FAIL=1)

echo [8/10] Optional full-image inference ...
"%LC_PY%" -W ignore tests\test_full_image_inference.py || (echo       FAIL  full-image inference & set FAIL=1)

echo [9/10] Edge reconciliation ...
"%LC_PY%" -W ignore tests\test_edge_reconciliation.py || (echo       FAIL  edge reconciliation & set FAIL=1)

echo [10/10] Full classification of the sample image (quick test mode, no AI) ...
"%LC_PY%" -W ignore classify.py samples\sample.jpg.jpeg --prompt "road, waterbody, forest" --method classic --out outputs\self_check > "%TEMP%\lc_run.txt" 2>&1 || goto :runfail
if not exist outputs\self_check\sample_classified.tif goto :runfail
if not exist outputs\self_check\sample_landcover.gpkg goto :runfail
if not exist outputs\self_check\sample_preview.png goto :runfail
if not exist outputs\self_check\sample_areas.csv goto :runfail
echo       OK  all 4 output files made in outputs\self_check
findstr /r /c:"^ *[0-9]  [a-z]" "%TEMP%\lc_run.txt"
goto :end

:runfail
echo       FAIL  classification did not finish:
type "%TEMP%\lc_run.txt"
set FAIL=1
goto :end

:nopython
echo       FAIL  not found: "%LC_PY%"
echo       Run setup_env.bat, or write the folder of your AI install in local_path.txt.
set FAIL=1

:end
echo.
if %FAIL%==0 (echo ALL CHECKS PASSED) else (echo SOME CHECKS FAILED - see the messages above)
echo.
pause
exit /b %FAIL%
