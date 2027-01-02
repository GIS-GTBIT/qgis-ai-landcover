# Project status

Last update: 2027-01-02

**Goal now:** land-cover mapping. Colour in what is on the ground (road, water, forest, building...)
in a satellite or drone image, and measure it, inside QGIS.

**Later idea, not confirmed yet:** flood-risk mapping.

## Done

- The whole tool works: image -> AI -> coloured map, polygons, area table and preview -> QGIS.
- Three ways to use it: `classify.bat`, plain-English `ask.bat`, and two QGIS Toolbox tools.
- **Known points -> GeoTIFF, 2027-01-02:** `georeference.bat` gives a photo its place on the map, so areas come out in
  hectares. It finds mistakes in the points and marks the worst one. On the campus example every error is under 0.04 m.
- **One Tool, parts 1 and 2 of 4, 2027-01-02:** `one_tool.bat` opens one window: choose a photo, click the known points on
  the photo and on a map, check it on the map, then save a GeoTIFF or find land cover (AI or quick test) with a progress
  bar, Stop, and the colours on the photo with hectares per class. Tested in Edge; the owner still has to try part 2 by hand.
- **Phase 1 (basic fixes), 2026-12-31, now in `main`:**
  - Notes files, `.gitignore`, and temporary files and the zip no longer tracked by Git.
  - Installing on a new computer works again. Tested with a real install in an empty folder.
  - No fixed personal paths in the code. `local_path.txt` says where the AI install is.
  - Tiny leftover pieces and broken polygons are gone.
  - AI is the main method. Colour rules ("Classic") stay as a helper and quick test mode.

## In progress

- **One Tool** (`docs/One-Tool-UI-and-Flow-Spec.pdf`, 4 parts on page 10). Part 1 is committed. Part 2 is built and not
  committed yet. The attribute table, CSV and "Open in QGIS" come in part 3.
- The `georeference.bat` tool is on branch `georeference`, not in `main` yet.
- Still to try by hand: `georeference.bat` with a real photo and hand-picked points. The campus points were
  calculated, not picked by hand, so real errors will be bigger (a few metres is normal).
- Still to check by hand: both tools inside the real QGIS window (`TESTING.md`, Part E).
  They were only tested with QGIS's own Python, without the window.

## Known problems

| Problem | What it means |
|---|---|
| Straight edges at tile borders | Big images are cut into 640 px squares and each is searched alone, so a coloured area can stop in a straight line. |
| AI calls roofs forest | On the campus photo (road, waterbody, forest) the AI coloured many roofs in the lower right as forest, with straight tile borders, and whole blocks at the bottom as road. So its 19.08 ha forest and 4.89 ha road are too high. Seen on 2027-01-02; the cause is in the AI step, not in the window. |
| Buildings merge into blocks | One "building" polygon can cover a whole neighbourhood, streets included. Do not use it to count buildings. |
| Accuracy not measured | The percentages are shares of the image, not how correct the map is. Check maps by eye. |
| Saved examples have no real areas | The results in `outputs/` come from photos without a location, so their areas are in pixels. Photos can get a location with `georeference.bat` now. |
| Tilted photos: area table is off | `georeference.bat` marks the blank edges, but `classify.py` does not read that mark. It counts them as part of the image, so percentages are too low, and the colour rules can mark a thin strip along the edge as forest. In a test with a 20 degree tilt, forest went from 45 % to 26 %. |
| Hills and slanted photos | `georeference.bat` can move, turn and stretch a photo, but not bend it. Expect bigger errors there. |
| One Tool: some messages only in English | When points are impossible (for example lat and lon swapped), the message comes from `landcover/georef.py`, which has only English texts. |
| GeoTIFF with blank edges | If a photo already comes as a GeoTIFF with blank (black) edges, areas are a little wrong: 15.96 instead of 17.12 ha forest and 1.29 instead of 0.87 ha road in a test. One Tool says so in the result. The original photo with points does not have this problem. |
| Changing points after the AI ran | The old areas no longer fit, so One Tool asks to run land cover again, also if only one point moved a little. |
| AI is slow without an NVIDIA GPU | About 7 minutes for a 1024 x 768 image. |
| Optional Claude mode not tested | Needs an API key. Without one, `ask.bat` uses its built-in rules. |

Good to know:

- The example results in `outputs/` were made **before** Phase 1 and are kept on purpose for comparison.
  They still contain tiny and broken shapes.
- The PDF report (28 December 2026) also describes the tool before Phase 1. Its problems 3 (tiny polygons)
  and 5 (installation) are fixed now.
- Keep `transformers` at 4.57.6 and `huggingface-hub` at 0.36.2. Newer major versions break the AI.
- The old project zip is still inside Git's history, so downloading the full history stays about 30 MB.

## Next steps

1. The owner tries part 2 of One Tool by hand. After an OK, build part 3 (attribute table, edits, CSV, QGIS),
   then part 4 (full test, guides, `self_check.bat`). Decide in part 3 what happens to edits when land cover runs again.
2. Check the two tools in QGIS (`TESTING.md`, Part E).
3. Try `georeference.bat` by hand (`TESTING.md`, C4 and C5), then bring branch `georeference` into `main`.
4. For the old commands: make `classify.py` skip blank edges. Its closing tip should also mention `georeference.bat`; it only names the
   QGIS Georeferencer now.
5. Decide what Phase 2 is. Suggestions from the PDF report, not decided yet:
   - fix the straight edges at tile borders,
   - hand-label a few areas to measure accuracy,
   - use images with real map coordinates to get square metres and hectares (possible now with `georeference.bat`).
6. Later: decide whether to do flood-risk mapping.
