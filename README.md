# AI Land-Cover Classification for QGIS

A tool that looks at a satellite or drone picture and colours in **what is on the ground** —
roads, water, forest, buildings, grass… — using AI. The results open in QGIS already coloured,
with a table of how much area each class covers.

---

## 1. What is "land-cover classification"?

A satellite image is just millions of coloured dots (pixels). **Classification** means giving each
pixel a label: *this pixel is road, this one is water, this one is forest*. The result is a **map**
where every class has its own colour, so you can measure for example "how much of this area is forest?".

**AI is the main method.** The tool always uses it unless you ask for a quick test.

| Method | How it works | Speed (laptop without NVIDIA GPU) | Quality |
|---|---|---|---|
| **AI** (main method) | **LangSAM**: *GroundingDINO* reads your words (e.g. "road") and draws boxes around matching things; *Segment Anything 2* then traces their exact outline. | slow: ~15–25 s per phrase per tile (+ ~1 min to load the models); about 6 minutes for a 1024×768 image | best; understands any class name |
| **Classic** (helper) | Simple colour + texture rules (green-ness index "ExG", blue-ness, grey and long-thin shapes). | fast: ~10 seconds | less accurate for roads; only knows forest, grass, water, road, building (red roofs), bare soil |

Classic has two jobs: the AI method uses its colour rules to **check and find water**, and you can use it
as a **quick test mode** (`--method classic`, or the word "fast" in a sentence) to see if everything works.

---

## 2. Install on a new computer

You need Windows, [QGIS](https://qgis.org), an internet connection and several GB of free disk space.

1. **Get the project.** On its GitHub page: green **Code** button → **Download ZIP** → unzip it
   (for example into your Documents folder).
2. **Install "uv"** (a small program that installs the AI parts). Press the **Windows key**, type `cmd`,
   press **Enter**, then type this and press Enter. Close the window afterwards.
   ```
   winget install astral-sh.uv
   ```
3. **Optional: choose another drive.** The AI parts normally go into the project folder. If that drive is
   almost full, create a file called `local_path.txt` in the project folder with Notepad and write
   one folder path in it, for example `E:\my-ai-folder`.
4. **Double-click `setup_env.bat`** and wait (about 15 minutes) until it says **Setup finished**.
   It never replaces an AI install that already exists.
5. **Double-click `self_check.bat`.** It should end with **ALL CHECKS PASSED**.
6. **Add the two tools to QGIS** (section 5).

The first AI run also downloads the AI models (~1.5 GB, only once).

### Where the AI parts are

The tool looks for two folders, `venv` (the AI Python, ~2 GB) and `models` (the AI model files, ~1.5 GB):

1. If `local_path.txt` exists: inside the folder written in it.
2. If not: inside the project folder.

If yours are somewhere else, fill in `python_exe` and `model_cache_dir` in `config.yaml`. Normally both stay empty.
`local_path.txt` is only for your own computer, so it is never saved in Git.

The model files are:
* **GroundingDINO Swin-B** (`groundingdino_swinb_cogcoor.pth`, ~900 MB) + its text model *bert-base-uncased* (~420 MB) — finds things from text.
* **SAM 2 Hiera-Tiny** (`facebook/sam2-hiera-tiny`, ~150 MB) — draws precise outlines.

### Project folder

```
qgis-ai-landcover/
├── README.md              <- this guide
├── TESTING.md             <- step-by-step test that everything works
├── CHANGELOG.md           <- what changed and when
├── CLAUDE.md              <- rules for Claude (the AI assistant that helps with the code)
├── docs/STATUS.md         <- what is done, known problems, next steps
├── config.yaml            <- SETTINGS: colours, AI sensitivity, minimum sizes (edit with Notepad)
├── local_path.txt         <- optional, only on your computer: where the AI parts are
├── classify.py            <- the tool
├── classify.bat           <- shortcut to run the tool (no setup needed)
├── ask.bat / ask.py       <- PLAIN-ENGLISH interface ("find roads and trees")
├── georeference.bat / .py <- gives a photo its place on the map (section 6)
├── self_check.bat         <- one-click check that everything works
├── setup_env.bat          <- installs the AI parts (once per computer)
├── _paths.bat             <- helper: tells the other .bat files where the AI parts are
├── requirements.txt       <- exact library versions that work
├── landcover/             <- the program's parts
│   ├── ai_segment.py      <- AI method (LangSAM)
│   ├── classic.py         <- colour rules (water check for the AI + quick test mode)
│   ├── nl.py              <- understands plain-English requests
│   ├── tiling.py          <- cuts big images into 640x640 tiles
│   ├── postprocess.py     <- cleaning, merging classes, making polygons
│   ├── report.py          <- area table, CSV, preview picture
│   ├── imageio.py         <- reads images + location info
│   ├── georef.py          <- the maths for georeference.bat
│   ├── styles.py          <- makes QGIS colour styles
│   └── settings.py        <- reads config.yaml and local_path.txt
├── qgis/
│   ├── landcover_processing.py  <- QGIS tool: AI Land Cover Classification
│   ├── landcover_ask.py         <- QGIS tool: Ask in plain English
│   ├── make_project.py          <- makes the QGIS project for "open in qgis"
│   └── styles/                  <- ready-made QGIS styles (.qml)
├── tests/                 <- automatic checks (self_check.bat runs them)
├── samples/               <- put your images here
└── outputs/               <- results appear here (new results are not saved in Git)
```

---

## 3. What each output file is

For an image called `sample.jpg` the results go into `outputs\sample\`:

| File | What it is |
|---|---|
| `sample_classified.tif` | **Classified raster.** Same size as your image; each pixel holds a number: `0` = unclassified, `1` = first class in your prompt, `2` = second, … (e.g. 1 = road, 2 = waterbody, 3 = forest). |
| `sample_classified.qml` | QGIS colour style for the raster (QGIS uses it automatically). |
| `sample_landcover.gpkg` | **Polygons** (GeoPackage). One shape per patch, with columns `class_id`, `class_name`, `color` and `area_m2` (if the size is known) or `area_px` (pixels). |
| `sample_landcover.qml` | QGIS colour style for the polygons. |
| `sample_preview.png` | **Picture**: original, classified map and overlay side by side, with a legend. |
| `sample_areas.csv` | **Area table**: pixels, area (m² and hectares when known) and % per class. Opens in Excel. |
| `sample_classes.csv` | Legend: class number → name → colour. |

### Results on the sample image (`samples\sample.jpg.jpeg`, prompt `road, waterbody, forest`)

| Class | AI, the main method (pixels / %) | Classic, quick test (pixels / %) |
|---|---|---|
| 1 road | 94,139 / 12.0 % | 15,562 / 2.0 % |
| 2 waterbody | 653 / 0.1 % (swimming pools) | 379 / 0.05 % |
| 3 forest | 231,826 / 29.5 % | 314,354 / 40.0 % |
| 0 unclassified | 459,814 / 58.5 % | 456,137 / 58.0 % |

AI took ~7 minutes on a laptop without an NVIDIA GPU; Classic took ~7 seconds. (These are shares of the image, not
accuracy scores.) The examples in `outputs\sample_ai` and `outputs\sample_classic` were made before the shape
clean-up of 31 December 2026, so their numbers are slightly different.

What we learned on this image:
* The AI traces the **highway and local roads** well; it also marks the central car park as road (it is paved).
* The AI finds the **wooded neighbourhood** as one big forest area (houses under the trees included);
  the Classic method finds trees more pixel-by-pixel and also on the hillside.
* **Pools are too small for the AI** (10–15 px wide). So for `waterbody` the tool uses a *hybrid*:
  AI outlines (double-checked by colour, which removes blue-grey roofs) **plus** the colour rule for
  bright cyan water. The pools are found this way.

---

## 4. Run it from the terminal (command line)

1. Press the **Windows key**, type `cmd`, press **Enter**. A black window opens.
2. Go to the project folder – type this and press Enter:
   ```
   cd "%USERPROFILE%\Documents\qgis-ai-landcover"
   ```
   (If your project folder is somewhere else, open it in File Explorer, click the address bar, type `cmd` and press Enter.)
3. Put your image in the `samples` folder (or use its full path).
4. Run one of these:

   **Normal run (AI):**
   ```
   .\classify.bat samples\sample.jpg.jpeg --prompt "road, waterbody, forest"
   ```
   **Quick test mode (colour rules, less accurate for roads):**
   ```
   .\classify.bat samples\sample.jpg.jpeg --prompt "road, waterbody, forest" --method classic
   ```
   **More classes:**
   ```
   .\classify.bat samples\sample.jpg.jpeg --prompt "road, waterbody, forest, building, grass, bare soil"
   ```
   **Image without location info, but you know 1 pixel = 0.5 m:**
   ```
   .\classify.bat samples\sample.jpg.jpeg --prompt "road, forest" --pixel-size 0.5
   ```
5. Wait. The window shows progress and at the end prints an **area table** and where the files are.
6. Open `outputs\<image name>\<image name>_preview.png` to see the result.

Options:

| Option | Meaning |
|---|---|
| `--prompt "a, b, c"` | the classes, separated by commas. Order = class numbers 1, 2, 3… |
| `--method classic` | quick test mode with colour rules, less accurate for roads. If left out, the tool uses AI. |
| `--out folder` | where to save results (default `outputs\<image name>`) |
| `--pixel-size 0.5` | metres per pixel, for approximate m² areas on images without location info |
| `--tile-size 512` | tile size in pixels (default 640 from config); smaller = sees small things better, slower |

---

## 5. Run it from QGIS (Processing Toolbox)

### One-time: add the tool to QGIS

1. Open **QGIS**.
2. Menu **Processing → Toolbox** (the Toolbox panel appears on the right).
3. At the top of the Toolbox click the **Python icon** (yellow/blue snake) → **Add Script to Toolbox…**
4. Go to your project folder, open the `qgis` folder and choose **`landcover_processing.py`** → **Open**.
5. In the Toolbox, expand **Scripts → AI Land Cover**. You now see **AI Land Cover Classification**.
6. The first time you open the tool, set **Project folder** to your `qgis-ai-landcover` folder (the one that
   contains `classify.py`): click `…`, choose the folder, and run the tool. QGIS remembers it from then on, for both tools.

> QGIS keeps its **own copy** of the tool. After an update of the project, repeat steps 3–4 and say **Yes** to replace the old one.

### Every time: classify an image

1. Drag your image (JPG/PNG/TIF) into QGIS (or **Layer → Add Layer → Add Raster Layer**).
2. In the Toolbox, double-click **AI Land Cover Classification**.
3. Fill in:
   * **Input image** – choose your image layer (or click `…` to pick a file).
   * **Classes to find** – e.g. `road, waterbody, forest`.
   * **Pixel size** – leave `0` unless your image has no location info and you know the metres per pixel.
   * **Output folder** – leave it as it is (results go to `outputs\<image name>`), or click `…` → *Select Directory*.
   * **Project folder** – already filled in after the first time.
4. Click **Run**. The **Log** tab shows progress (the AI takes several minutes without an NVIDIA GPU).
5. When finished, two layers appear, already coloured:
   * *… classified* (the raster)
   * *… land cover polygons* (the vector, with areas – right-click → **Open Attribute Table**)

> If QGIS asks for a CRS (coordinate system) for a plain JPG, just click OK — the image has none.

---

## 5b. Just say what you want (plain-English interface)

Instead of remembering options, type a normal sentence.

**In the terminal** (open it in the project folder):
```
.\ask.bat "find roads, trees and water in satellite.png on my desktop"
.\ask.bat "how much forest is in the sample image? 0.5 m per pixel, open it in qgis"
.\ask.bat "map buildings and grass in the newest image in Downloads, ignore swimming pools"
.\ask.bat "detect 'solar panel' and roads in town.tif, more sensitive, save as town_run"
```
Or type `.\ask.bat` alone for **chat mode**: type one request after another. It remembers the
image and classes, so you can say *"now water too"* or *"same again but stricter"*. Type `help` for
examples and `quit` to stop.

**In QGIS:** add `qgis\landcover_ask.py` to the Toolbox the same way as in section 5
(Python icon → Add Script to Toolbox…). It appears as **AI Land Cover → Ask in plain English**:
one text box for your request, plus the image layer to use if the sentence doesn't name a file.

What it understands:

| You say… | It does… |
|---|---|
| roads / streets / highway, water / lake / sea / pool, trees / woods / vegetation, buildings / houses / roofs, grass / lawn, sand / bare soil | picks those classes (any other name works too: put it in quotes, `'solar panel'`, or write `classes: a, b`) |
| `satellite.png`, a full path, "the sample image", "the newest image on my desktop" | finds the image (looks in samples, Desktop, Downloads, Pictures, Documents) |
| fast / quick / classic / without AI | quick test mode (colour rules), less accurate for roads. Without these words it always uses AI. |
| "0.5 m per pixel", "30 cm resolution" | pixel size → areas in m² |
| "ignore swimming pools", "ignore patches smaller than 100 m2 / 50 pixels" | clean-up settings for this run only |
| "everything except buildings", "without trees" | all classes, minus those |
| "more sensitive" / "stricter", "small tiles" | AI fine-tuning for this run |
| "how much / what percentage …" | answers the question in plain words at the end |
| "open in qgis" | makes a QGIS project (photo + coloured polygons) and opens it |
| "save as myname" | results go to `outputs\myname` |

Before running, it always prints **"Here is what I understood"**, so you can check it.
Settings changed in a sentence apply **to that run only**. Your `config.yaml` is never changed.

### How it works (behind the scenes)
1. **Understanding**: `landcover\nl.py` reads the sentence and fills in a *plan*
   (image, classes, method, pixel size, clean-up…). By default it uses **built-in rules**: word lists
   (e.g. *woods, greenery → forest*) and patterns (e.g. *"50 cm per pixel"* → 0.5). They work
   offline and cost nothing.
2. **Optional: Claude**: if an Anthropic API key is set (`ANTHROPIC_API_KEY`), the sentence is sent
   to Claude (model `claude-opus-5-5`), which fills in the **same plan** as strict JSON. That helps
   with unusual wording. The request includes your sentence and the **names of image files** in the
   folders above, nothing else (no images). Every value Claude returns is checked before use. If
   Claude can't be reached, it falls back to the built-in rules. Use `--claude no` to never send
   anything. A request costs a fraction of a cent.
3. **Running**: the plan becomes normal `classify.py` options, plus one-run settings
   (`--set classes.waterbody.min_area_px=400`), and the classification runs as before.
4. **Answering**: it reads the area table and writes a short answer. For "open in qgis" it builds a
   `.qgz` project with `qgis\make_project.py` and opens it.

To get a key: create an account at console.anthropic.com → API keys → create a key, then (one time,
in cmd) `setx ANTHROPIC_API_KEY "your-key"` and open a new terminal window.

---

## 6. Images without location (plain JPG / PNG)

A normal JPG has **no real-world position**, so the tool works in **pixel coordinates** and reports
areas in **pixels**. To get real areas (m²):

**Option A – quick estimate:** add `--pixel-size` (metres per pixel), e.g. `--pixel-size 0.3`.

**Option B – type points you know (accurate):** see the next part.

**Option C – georeference the image in QGIS (accurate, with the mouse):**
1. **Layer → Georeferencer…**
2. In the Georeferencer window: **File → Open Raster** and pick your image.
3. Click **Add Point**, click a spot on the image (e.g. a road crossing), then **From Map Canvas** and
   click the same spot on a basemap (add one via **XYZ Tiles → OpenStreetMap** in the Browser panel). Do this for **at least 4 points** spread around the image.
4. **Settings → Transformation Settings**: Transformation *Polynomial 1*, Target CRS e.g. your local UTM zone, output file `my_image_georef.tif`.
5. **File → Start Georeferencing**. You get a GeoTIFF with coordinates.
6. Run the tool on that GeoTIFF — areas are now in m² and the layers sit in the right place on the map.

### Option B: give a photo its place with `georeference.bat`

You show the tool a few spots in the photo and say where they are in the real world. It makes a **GeoTIFF**: the
same photo with its location inside. Your original photo is never changed.

**Try the example** (a campus in Berkeley, California):
```
.\georeference.bat samples\campus_photo.jpg --points samples\campus_photo_points.csv
```
The result is `samples\campus_photo_geo.tif`. At the end the tool prints the `ask.bat` command to use next.

**Your own photo:**
1. Choose **6 or more** spots that you can see in the photo *and* on Google Maps, such as road crossings or building
   corners at ground level. Spread them over the whole photo. 4 is the minimum.
2. Run `.\georeference.bat my_photo.jpg`. It asks for the points one by one:
   * **Pixel x, y**: open the photo in Paint and hold the mouse on the spot. Paint shows the numbers at the bottom left.
   * **Lat, lon**: right-click the same spot in Google Maps and click the numbers to copy them.
3. Press **Enter** on an empty line when you have finished. Your points are saved as `my_photo_points.csv`. To correct
   one, open that file with Notepad, then run the command again with `--points my_photo_points.csv`.

**Reading the error table.** For each point, the tool uses the *other* points to work out where it should be. The error
is how far off it is, in metres. The most suspicious point is marked `<- worst`. If an error is over 10 m, the tool
asks before it saves.

| Good to know | |
|---|---|
| Points file | columns `pixel_x,pixel_y,lat,lon`; pixels count from the top-left corner; south and west get a minus sign |
| Only 4 points | the tool can see *that* something is wrong, but not *which* point. Use at least 5, better 6. |
| `--yes` | saves without asking, even if an error is over 10 m. Replacing an existing file is always asked. |
| Works best for | photos taken straight down over fairly flat ground. Hills and slanted photos give bigger errors. |
| Tilted photos | the result gets blank edges. The area table counts them as part of the image, so **percentages are too low**, and a thin strip along the edge can be marked as forest by the quick test mode. |

---

## 7. Changing settings (config.yaml)

Open `config.yaml` with **Notepad**. Useful things to change:

* **Colours**: `color: "#1f6fe5"` under each class.
* **AI words**: `ai_prompt:` — the exact words sent to the AI. E.g. class `forest` uses `"trees"`.
  It can be one text (`"road . highway"` = one search) or a **list** (`["water", "swimming pool"]` =
  one search per phrase, merged — slower, but finds more).
* **Giant boxes**: `max_box_fraction: 0.8` — for broad words the AI often draws one box around the
  *whole* tile meaning only "it's somewhere in here"; such boxes are ignored.
* **AI sensitivity**: `box_threshold` / `text_threshold` (0–1).
  *Lower* (e.g. 0.18) = finds more (and more mistakes). *Higher* (e.g. 0.35) = finds less but surer.
* **Remove small pieces**: `min_area_px` (pixels) or `min_area_m2` (square metres, when size is known).
  **Swimming pools** are detected as water. To **exclude pools**, raise `waterbody → min_area_px`
  (e.g. `400`) or set `min_area_m2: 100`.
* **New classes**: just type them in your prompt (e.g. `"solar panel, parking lot"`). They get an
  automatic colour. Add an entry under `classes:` to choose the colour/words/thresholds yourself.
* **Overlaps**: if two classes claim the same pixel, the one with the **higher confidence** wins.

---

## 8. How to get better results

1. **Tune thresholds per class** in `config.yaml` — lower if things are missed, higher if there are false detections.
2. **Use more specific words** in `ai_prompt`: `"asphalt road"`, `"highway"`, `"dense tree canopy"`,
   `"swimming pool"`, `"lake"`, `"red tile roof"`. Try a few and compare the preview PNG.
3. **Higher-resolution images** (smaller metres per pixel) help the AI see roads and buildings.
4. **Georeferenced GeoTIFF input** gives real m² areas and lets you use `min_area_m2`.
5. **Tile size** (`tile_size`, default 640): smaller (512) makes the AI look "closer" — better for small things like pools and buildings, but slower; larger (1024) is faster and better for big areas like forests.
6. **Bigger SAM model** (`sam_model: sam2-hiera-small` or `-large`) traces outlines more precisely (bigger download, slower).
7. **A computer with an NVIDIA GPU** makes the AI method 10–50× faster.
8. For the **quick test mode**, adjust the colour rules in the `classic:` section (e.g. `exg_threshold`).

---

## 9. Troubleshooting

| Problem | Fix |
|---|---|
| `AI Python not found` | the AI parts are not installed, or `local_path.txt` points to the wrong folder: check it (section 2), or run `setup_env.bat` |
| `Project folder is missing or wrong` in QGIS | in the form, set **Project folder** to the folder that contains `classify.py` |
| `'BertModel' object has no attribute 'get_extended_attention_mask'` | transformers 5 got installed; in cmd run `uv pip install --python "<install folder>\venv\Scripts\python.exe" "transformers==4.57.6"` (`<install folder>` = the folder in `local_path.txt`, or the project folder) |
| AI very slow | normal without GPU; use fewer classes or `--tile-size 768`. To only test that things work, use `--method classic` |
| Out of memory | lower `tile_size` in `config.yaml` (e.g. 512) |
| Class finds nothing | lower its `box_threshold`/`text_threshold`, or try other words in `ai_prompt` |
