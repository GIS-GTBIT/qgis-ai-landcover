# Changelog

Newest first. Each entry says what changed, why, which files, and what is next.

## 2027-01-02 - One Tool, part 2: land cover in the window

- **What:** step 3 finds land cover with the AI or the quick test: choose classes or type own words, see a time estimate,
  a progress bar with the current activity, and Stop. Step 4 shows the colours on the photo, and hectares and number of
  shapes per class. If a run fails, the window says why and what to do. Points, location and an older result stay.
- **Why:** so the owner needs no commands, and can use the AI on a photo right after giving its location.
- **How:** `classify.py` (unchanged) runs as a separate process on a work file with the original pixels and the tilted
  location, so there are no blank edges. An installed AI is started without internet first, because it would otherwise wait
  for the internet. Only if its files are missing it goes online to download them.
- **Fixed in `landcover/imageio.py` (one line):** the pixel area of a tilted image was too small. The campus photo turned by
  20 degrees gave 15.12 ha forest in the area table and now gives 17.12 ha, the same as not turned.
- **Files:** `landcover/onetool.py`, `one_tool.py`, `web/index.html`, `web/app.js`, `web/style.css`,
  `tests/test_one_tool.py` (10 new tests), `landcover/imageio.py`, `docs/STATUS.md`
- **Next:** the owner tries it by hand, then part 3 (attribute table, CSV, QGIS).

## 2027-01-02 - One Tool, part 1: the window, points, map check and GeoTIFF

- **What:** `one_tool.bat` opens one window in Hinglish or English. Choose a photo, click a place in the photo and the same
  place on a map (OpenStreetMap, satellite or an own map link) or paste lat, lon. The tool shows each point's error, marks
  a wrong point in red, refuses fewer than 4 points and asks first if an error is over 10 m. Then you see the photo on
  the map, confirm, and save the GeoTIFF. The same photo gets its points back. A GeoTIFF with a location skips the points.
- **Why:** the owner wants one tool instead of several commands, and points given by clicking.
- **How:** a small server that only this computer can reach, made with Python's own library, and a page shown by Microsoft
  Edge. The points maths is still `landcover/georef.py`, unchanged. The original photo is only copied. Results go to
  `outputs/one_tool/<photo name>/`. Map pictures come from the internet, and a place search sends only the typed name.
- **Different from the sample page:** the whole photo is shown (the sample cuts its edges off, which hid two of the six
  campus points), and recent photos take the place of the sample cards.
- **Files:** `one_tool.bat`, `one_tool.py`, `landcover/onetool.py`, `web/` (with Leaflet 1.9.4 and its licence),
  `tests/test_one_tool.py` (all new), `.gitignore`, `docs/STATUS.md`. `samples/campus_photo_geo.tif.aux.xml` is no longer
  tracked and such files are ignored, because QGIS makes them by itself.
- **Next:** the owner tries it by hand, then part 2 (land cover in the window).

## 2027-01-02 - Plan for one tool that does everything (no code yet)

- **What:** a 5-page plan in Hinglish with example screens. One window: choose a photo, click the known points on the
  photo and on a map, then find land cover with an attribute table, or save the GeoTIFF. Both choices are always shown.
- **Why:** the owner wants one tool instead of several, with known points for every photo.
- **Files:** `docs/One-Tool-Plan.pdf` (new), `docs/STATUS.md`
- **Next:** the owner answers the 3 questions on the last page, then part 1 can start.

## 2027-01-02 - New tool: give a photo its place on the map

- **What:** `georeference.bat` takes a photo and at least 4 known points, and saves a GeoTIFF with the real location.
  The points come from a CSV file, or you type them one by one. It stops with a clear message if the points have
  mistakes, shows each point's error in metres, marks the worst point, and asks before saving if an error is over 10 m.
- **Why:** a plain JPG has no location, so areas were only in pixels. With a GeoTIFF they are in m2 and hectares.
- **How the worst point is chosen:** not simply the biggest error, because one wrong point also makes the others look
  bad. In 144 tries with a point moved by 100 m, "biggest error" blamed the wrong point 24 times, the corrected score 0 times.
- **Files:** `landcover/georef.py`, `georeference.py`, `georeference.bat`, `tests/test_georef.py` (all new),
  `self_check.bat` (runs the new tests, now 7 steps), `.gitignore` (skips `samples/*_geo.tif`), `README.md`,
  `TESTING.md`, `docs/STATUS.md` (also corrected: Phase 1 is already in `main`)
- **Known limit:** for tilted photos, `classify.py` counts the blank edges as part of the image (see `docs/STATUS.md`).
- **Next:** try it with a real photo and hand-picked points, then bring the branch into `main`.

## 2027-01-02 - Campus sample photo and its known points

- **What:** added a photo of Berkeley, California without a location, six points with known lat/lon, and a note
  that says where the photo comes from. No code changed.
- **Why:** they are the example for the planned tool that gives a photo its place on the map from typed points.
- **Files:** `samples/campus_photo.jpg`, `samples/campus_photo_points.csv`, `samples/SOURCES.md`, `docs/STATUS.md`
- **Next:** build that tool on branch `georeference`.

## 2026-12-31 - Phase 1: basic fixes

### 1. Notes files
- **What:** added rules for Claude, a status page and this changelog.
- **Why:** so a new Claude chat (or person) can understand the project by reading a few files.
- **Files:** `CLAUDE.md`, `docs/STATUS.md`, `CHANGELOG.md`

### 2. Cleaner repo
- **What:** Git now ignores temporary files, the AI install, zips and new results. The project zip, all
  `__pycache__` files and `outputs/self_check` are no longer tracked. The other example results stay.
- **Why:** they made the repo big and messy. All code in the zip was identical to the code in the repo.
- **Files:** `.gitignore`, `.gitattributes` (keeps Windows line endings in `.bat` files)

### 3. Installation fixed
- **What:** `huggingface-hub` 2.4.0 -> 0.36.2. Fixed personal paths removed; an optional `local_path.txt` says
  where the AI install is. The QGIS tools ask for the project folder once and remember it.
  `setup_env.bat` refuses to replace an existing install.
- **Why:** the old library list could not be installed, and the paths only worked on one computer.
- **Files:** `requirements.txt`, `config.yaml`, `_paths.bat` (new), `classify.bat`, `ask.bat`, `self_check.bat`,
  `setup_env.bat`, `classify.py`, `landcover/settings.py`, `qgis/landcover_processing.py`, `qgis/landcover_ask.py`

### 4. Tiny and broken shapes fixed
- **What:** after merging the classes, pieces smaller than the class minimum are removed again. Pieces that touch
  only at a corner become separate polygons. Any shape that is still broken is repaired. The map, polygons,
  area table and preview all use the same cleaned result.
- **Why:** merging created 1-pixel leftovers, and corner-touching pieces made invalid polygons.
- **Result on the saved examples:** 0 invalid shapes everywhere; `gisImage` went from 274 polygons to 36.
- **Files:** `landcover/postprocess.py`, `classify.py`, `tests/test_postprocess.py` (new)

### 5. AI is the main method
- **What:** AI is the default everywhere. The QGIS tool has no Method choice any more. `--method classic` and the
  word "fast" still work as a quick test mode, and print a note that it is less accurate for roads.
- **Why:** AI is clearly better for roads. The colour rules stay because the AI uses them to check and find water.
- **Files:** `classify.py`, `ask.py`, `landcover/nl.py`, `qgis/landcover_processing.py`, `qgis/landcover_ask.py`

### 6. Guides updated
- **What:** install steps for a new computer, correct tile size (640), no personal paths, new test steps.
- **Why:** the guides must match the changes above.
- **Files:** `README.md`, `TESTING.md`, `self_check.bat`, `tests/test_nl.py` (only a comment)

**Next:** check both tools in the QGIS window (`TESTING.md`, Part E), then choose Phase 2.
