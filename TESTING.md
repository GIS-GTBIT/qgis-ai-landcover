# How to test that everything works

Do the parts in order. Each step says **what to do** and **what you should see**.
Total time: about 30 minutes (most of it is waiting for the AI method).

---

## Part A: Automatic check (1 minute)

1. Open your project folder (`qgis-ai-landcover`) in File Explorer.
2. Double-click **`self_check.bat`**.
3. ✅ You should see ten numbered steps with `16 passed, 0 failed`, `8 passed, 0 failed`,
   then 6, 7, 11 and 16 tests (each suite followed by `OK`), an area table, and at the end
   **ALL CHECKS PASSED**. Press any key to close.

If something says `FAIL`, stop here and look at the Troubleshooting table at the bottom.

---

## Part B: Open a terminal in the project folder (used in Parts C–D)

1. In File Explorer, open your project folder (`qgis-ai-landcover`).
2. Click in the **address bar** (where the folder path is shown), type `cmd`, press **Enter**.
   A black window opens, already in the right folder.

---

## Part C: The command-line tool

**C1. Quick test mode (colour rules)** - type and press Enter:
```
.\classify.bat samples\sample.jpg.jpeg --prompt "road, waterbody, forest" --method classic
```
✅ In about 10 seconds: the line `Quick test mode (colour rules), less accurate for roads`, then an area table with road ≈ 2.0 %, waterbody ≈ 0.1 %, forest ≈ 40.0 %.
Open `outputs\sample\sample_preview.png`. You'll see the photo, the coloured map and the overlay.

**C2. The normal AI run (slow, 6–8 minutes)** - AI is the main method, so you don't have to name it
```
.\classify.bat samples\sample.jpg.jpeg --prompt "road, waterbody, forest" --out outputs\test_ai
```
✅ You see `Model ready`, then lines like `tile 1/4  road ... objects=7`.
At the end: road ≈ 12 %, waterbody ≈ 0.1 % (the pools), forest ≈ 29.5 %.
In `outputs\test_ai\sample_preview.png`, the highway and local roads should be grey and the
wooded area green.

**C3. Real areas with a pixel size**
```
.\classify.bat samples\sample.jpg.jpeg --prompt "forest" --method classic --pixel-size 0.5 --out outputs\test_m2
```
✅ The table now has **Area m2** and **Hectares** columns (forest ≈ 78,600 m² ≈ 7.9 ha).

---

### C4. Optional tile spacing checks (PowerShell)

Open PowerShell at the repository root. These commands use no AI weights.

```powershell
$py = '.\venv\Scripts\python.exe'
& $py tests/test_tile_edge_experiments.py
& $py tests/test_tiling.py
& $py tile_edge_experiments.py city --geometry
& $py tile_edge_experiments.py village --geometry
```

Expect six experiment tests and seven tiling tests to pass. The geometry
commands use only the recorded dimensions. Both cases should produce six
windows per mode. City x origins change from [0, 512, 521] to [0, 260, 521].
Village x origins change from [0, 512, 1016] to [0, 508, 1016].

For a slower AI check, use the [Stage 6C procedure](docs/phase2/tile-edges.md#stage-6c).
The classifier accepts `--set "tiling.spacing=even"` for one run. The default
is `legacy`. The two sample images have identical windows under both modes,
so also check geometry on the city and village dimensions.

### C5. Optional full-image inference (PowerShell)

The first two commands use no weights. The last runs real AI and can take several minutes.

```powershell
$py = '.\venv\Scripts\python.exe'
& $py tests/test_full_image_inference.py
& $py tile_edge_experiments.py sample --variants legacy legacy-full even even-full --plan
.\classify.bat samples\sample.jpg.jpeg --method ai --prompt "road, waterbody, forest, building" --set "ai.full_image.enabled=true" --out outputs\test_full
```

Expect 11 tests to pass. Check for four tiles, 20 tiled detector calls and five extra
calls in a completed `FULL_IMAGE` event. Check that the raster is 1024 × 768 and that
the water colour rule logs once. Repeat with `samples\satellite.png` to see
`single_tile` and zero extra calls. An invalid `--set "ai.full_image.max_dimension=0"`
should fail before model loading. The [Stage 6D guide](docs/phase2/tile-edges.md#stage-6d)
includes matched benchmark commands and sample measurements.

### C6. Optional edge reconciliation (PowerShell)

```powershell
$py = '.\venv\Scripts\python.exe'
& $py tests/test_edge_reconciliation.py
$modes = 'legacy','even','even-full','even-edge','even-full-edge'
& $py tile_edge_experiments.py sample --variants $modes --plan
```

Expect 16 offline tests to pass. The plan should keep the same four windows
and class IDs across the five sample configurations. For a real AI run use

```powershell
.\classify.bat samples\sample.jpg.jpeg --method ai --prompt "road, waterbody, forest, building" --set "tiling.spacing=even" --set "ai.edge_reconciliation.enabled=true" --out outputs\test_edges
```

Look for 20 tiled detector calls, an `EDGES` completion record and one water
colour addition. With `samples\satellite.png` expect `single_tile` instead.
Use the [Stage 6E procedure](docs/phase2/tile-edges.md#stage-6e) to compare results.
The city and village runs are postponed to Stage 6G.

---

## Part D: The plain-English interface (terminal)

**D1. One request with a question**
```
.\ask.bat "how much forest and water is in sample.jpg.jpeg? ignore swimming pools, fast"
```
✅ First you see **"Here is what I understood"**: Classes forest, waterbody; Method Quick test mode;
Pools left out. At the end there's an **Answer:** line, e.g. *"Forest covers 40.0% of the image"*.

**D2. Only show what it understood (nothing runs)**
```
.\ask.bat --dry-run "find highways and lakes in satellite.png on my desktop, 50 cm per pixel, save as naples"
```
✅ Image = your Desktop `satellite.png`, Classes = road, waterbody, Pixel = 0.5 m, Save to = `outputs\naples`.

**D3. Chat mode**
```
.\ask.bat
```
Then type these one at a time (Enter after each):
```
help
find trees in satellite.png, fast, save as chat_test
now water too, quick, save as chat_test
quit
```
✅ `help` shows examples. The second request shows **Classes: forest, waterbody**, so it
remembered the image and the earlier class. `quit` says **Bye!**

**D4. A mistake on purpose**
```
.\ask.bat "find roads in nothere.png"
```
✅ It says it could not tell which image you mean and lists the images it can see. It should not crash.

**D5. Open in QGIS** (close any unsaved QGIS work first)
```
.\ask.bat "find roads, trees and water in satellite.png, fast, open it in qgis, save as qgis_test"
```
✅ QGIS opens by itself with 3 layers: the coloured **land cover polygons** on top,
**classified** (switched off), and the **photo** underneath, with the colours lined up on the photo.

---

## Part E: Inside QGIS (Processing Toolbox)

**E1. Add (or re-add) both tools** (only needed once, and again after updates, because QGIS keeps its own copy)
1. Open QGIS → menu **Processing → Toolbox**.
2. Python icon (two snakes) at the top of the Toolbox → **Add Script to Toolbox…**
3. Go to your project folder → `qgis` → choose `landcover_processing.py` → **Open**.
   If it asks to replace the old one → **Yes**.
4. Repeat steps 2–3 with **`landcover_ask.py`** (same folder).
5. ✅ Under **Scripts → AI Land Cover** you see **AI Land Cover Classification** and **Ask in plain English**.

**E2. Load the photo**
Drag `samples\sample.jpg.jpeg` from File Explorer into the QGIS map. If QGIS asks for a CRS, click **OK**.

**E3. Classification tool** (uses AI: 6–8 minutes)
1. Double-click **AI Land Cover Classification**. ✅ There is no "Method" choice any more.
2. First time only: leave **Project folder** empty and click **Run**. ✅ QGIS tells you the Project folder is
   missing or wrong. Now click `…` next to it and choose your `qgis-ai-landcover` folder.
   (If it is already filled in, QGIS remembered it. Go on.)
3. Input image = `sample`, Classes = `road, waterbody, forest`, leave the output folder as it is. Click **Run**.
4. ✅ The log shows the area table, and two new coloured layers appear.
   In the Layers panel, drag the **sample** photo layer to the bottom so you can see it under the colours.
5. Right-click **sample land cover polygons** → **Open Attribute Table**.
   ✅ Columns `class_id`, `class_name`, `color`, `area_px`.

**E4. Ask tool** (the word "quick" makes this a quick test)
1. Double-click **Ask in plain English**. ✅ **Project folder** is already filled in.
2. Type: `how much tree cover and water is there? ignore the swimming pools, quick`
3. Image = `sample` → **Run**.
4. ✅ The log shows "Here is what I understood", then an **Answer:**, and the layers are added.

---

## Part F: Your own image

1. Put any top-down satellite or drone image in `samples` (or leave it on the Desktop).
2. Run: `.\ask.bat "find roads, water and trees in YOURFILE.png, fast"`
3. Then do the real AI run (drop the word `fast`) and compare the two preview pictures.
4. If a class is missed: add `more sensitive`, or try other words (e.g. `'tree canopy'` in quotes).

---

## Part G (optional): Claude understanding

Only if you have an Anthropic API key.
1. In cmd: `setx ANTHROPIC_API_KEY "your-key"`, then **close and reopen** the terminal (Part B).
2. `.\ask.bat --dry-run "grab me the leafy bits and the blue stuff from my desktop pic"`
3. ✅ The first line says **"(using Claude)"** and the plan makes sense (forest, waterbody, satellite.png).
   Without a key it says "using built-in rules". That's expected, not an error.

---

## Troubleshooting

| You see | What to do |
|---|---|
| `FAIL  not found: ...python.exe` | the AI install is not where the tool looks → check the folder in `local_path.txt`. If there is no install yet, double-click `setup_env.bat` (takes ~15 min) |
| `transformers must be 4.x` | run `uv pip install --python "<install folder>\venv\Scripts\python.exe" "transformers==4.57.6"` (`<install folder>` = the folder in `local_path.txt`, or the project folder) |
| `'classify.bat' is not recognized` | type it with `.\` in front, and make sure the terminal is in the project folder (Part B) |
| AI run seems stuck at "Loading LangSAM" | normal for 20–60 s; the first-ever run downloads 1.5 GB |
| QGIS: tool not in Toolbox | redo E1; use the search box at the top of the Toolbox (`land cover`) |
| QGIS: "AI Python not found" | check the folder in `local_path.txt` |
| QGIS: "Project folder is missing or wrong" | choose the folder that contains `classify.py` |
| Colours don't line up with the photo | drag the photo layer to the **bottom** of the Layers panel |
| A test result is a bit different from the numbers here | small differences (± a few %) are fine; the AI can vary slightly |

When you've finished, you can delete the test folders in `outputs` (`test_ai`, `test_m2`, `sample`, `self_check`, `chat_test`, `qgis_test`).
