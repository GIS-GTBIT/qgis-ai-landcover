# Feature 6 · Tile-edge fix · Stage 6A

Analysis on 2027-01-01, branch `feature-tile-edges`, HEAD
`d5245fb7fd5141089301d3f6e169e70a5c986819`. No changes to classification, configuration or tiling.

**Fresh AI baseline blocked.** The original JFIFs are missing. The two files in
`samples/` are other scenes (1024 × 768 and 515 × 313). The old project ZIP also
lacks both originals. The saved previews identify the filenames and AI method.
Their photo panels are scaled for display and cannot replace the inputs.

## Evidence from the saved maps

These are **pre-Phase 1** examples present at the SHA above. Their generating SHA,
original image hashes, execution logs, times, hardware and exact model settings
are unknown. Phase 1 changed cleanup. Use these measurements to locate problems,
then collect fresh results before testing a fix.

| Scene and original | Width × height | Saved evidence |
|---|---:|---|
| City, `gisImage.jfif` | 1161 × 799 | [Preview](../../outputs/gisImage/gisImage_preview.png) · [Raster](../../outputs/gisImage/gisImage_classified.tif) · [Areas](../../outputs/gisImage/gisImage_areas.csv) |
| Village, `plot_3782_plot_images_1.jfif` | 1656 × 855 | [Preview](../../outputs/plot_3782_plot_images_1/plot_3782_plot_images_1_preview.png) · [Raster](../../outputs/plot_3782_plot_images_1/plot_3782_plot_images_1_classified.tif) · [Areas](../../outputs/plot_3782_plot_images_1/plot_3782_plot_images_1_areas.csv) |

Pixel counts checked against each raster. Percentages are image coverage. Accuracy
requires independent labels. Neither example supplies a ground scale.

| Class | City pixels (%) | Village pixels (%) |
|---|---:|---:|
| Road | 75,194 (8.11%) | 162,158 (11.45%) |
| Building | 208,936 (22.52%) | omitted from prompt |
| Forest | 20,931 (2.26%) | 151,620 (10.71%) |
| Grass | 24,468 (2.64%) | 309,474 (21.86%) |
| Unclassified | 598,110 (64.48%) | 792,628 (55.98%) |

### Where the lines occur

Compare labels across every pair of adjacent rows, then columns. Find the longest
uninterrupted run of differing labels in each direction, anywhere on the map.
A boundary at y compares rows y−1 and y. Intervals exclude the upper endpoint.
The class pair can vary within a run. This flags candidates, including real
straight features. Check the source image alongside the map.

| Scene | Horizontal | Vertical |
|---|---|---|
| City | 471 px at y=159, x in [95,566) | 59 px at x=640, y in [159,218) |
| Village | 272 px at y=215, x in [1381,1653) | 167 px at x=1152, y in [504,671) |

All four lines coincide with tile starts or ends below. The city overlay shows
red crossing streets and many roofs outside the block left unlabelled. Village
grass stops abruptly across fields near the right and bottom of the preview.

## Tile layout with the current config

`classify.py` passes 640, overriding the 1024 fallback in `landcover/tiling.py`.
Size is at least 64. Requested overlap is clamped to [0, size/2]. Here 128 px
gives a 512 px step. For each axis of length L up to 640 there is one start at
zero, clipped to L. Otherwise take multiples of 512 strictly below L−640, then
append L−640 to meet the far edge. Sort and remove exact duplicates. Combine
rows and columns in row order. No padding.

All windows below are 640 × 640. Origins are zero-based **(x column, y row)**
from the upper left. Each window covers [x,x+640) × [y,y+640).

| Tile | City | Village |
|---:|---|---|
| 1 | (0, 0) | (0, 0) |
| 2 | (512, 0) | (512, 0) |
| 3 | (521, 0) | (1016, 0) |
| 4 | (0, 159) | (0, 215) |
| 5 | (512, 159) | (512, 215) |
| 6 | (521, 159) | (1016, 215) |

- City horizontal overlaps are 128 and **631 px**. Tiles 2 and 3 share 98.6%
  of their width, as do 5 and 6. The last column adds only nine new columns.
  The middle column adds no unique coverage given the outer two, but skipping it
  would leave only 119 px overlap and could change predictions. Rows share 481 px.
- Village horizontal overlaps are 128 and 136 px. Rows share 425 px. The middle
  column covers ground missed by both outer columns.
- Six windows process 2,457,600 pixel positions per phrase, 2.65× city area or
  1.74× village area. These ratios describe repeated coverage, not elapsed time.
  The two prompts below imply 24 and 18 detector calls respectively.

## How AI produces the map

1. `classify.py` reads YAML and overrides, prepares model caches and builds
   numbered classes in prompt order. Use explicit AI. `imageio.py` reads the first
   three bands (or repeats the first), stretching non-byte data using positive
   pixel percentiles 1 and 99. It retains usable map coordinates, otherwise uses
   supplied pixel size or pixel units.
2. `ai_segment.py` loads LangSAM once per process. GroundingDINO Swin-B
   (BERT text encoder) proposes boxes per tile, class and phrase. Discard boxes
   over 80% of tile area. SAM 2 Hiera Tiny (`sam2-hiera-tiny`) generates masks
   for remaining boxes. Empty masks are skipped. Each accepted pixel receives
   the box confidence. Object totals can count the same feature several times.
3. Optional colour checks use the full image. Water requires at least 25% of
   mask pixels to pass. The hybrid step also adds Classic water scores by maximum.
   Neither test requests water. Within each class, pixelwise maximum combines
   masks, phrases and overlapping tiles (`paste_max`).
4. `postprocess.py` opens then closes each positive mask with a 3 × 3 square,
   removes small 8-connected regions and assigns newly filled pixels 99% of
   the best score in a 5 × 5 neighbourhood. Highest class score wins, first
   prompt wins positive ties and zero means unclassified. A second size filter
   removes small 4-connected remnants to zero. Configured square-metre minima
   take precedence when pixel area is known.
5. The final labels drive the indexed GeoTIFF, 4-connected GeoPackage polygons
   with geometry repair, QGIS styles, preview, legend and area CSVs.

| Class | Search phrase | Box / text thresholds | Minimum pixels |
|---|---|---|---:|
| Road | `road . highway` (one search) | 0.18 / 0.15 | 150 |
| Building | `building roof` | 0.25 / 0.25 | 60 |
| Forest | `trees` | 0.17 / 0.15 | 200 |
| Grass | `grass lawn` | 0.24 / 0.24 (defaults) | 150 |

### Why overlap can leave seams and blocks

Each crop changes the context and can cut an object off. A neighbouring tile
may miss it. A zero there cannot cancel a positive score in the overlap, and
the winning mask stops at the crop edge. There is no border weighting,
agreement check or reconciliation of object identities.

In the city raster, the largest 4-connected building patch has 199,321 of
208,936 building pixels (95.4%). Its bounding rectangle starts at (0,159),
is 640 × 388 and aligns with tile 4. The block already exists in the raster
before polygon conversion.

A detector box can include several roofs and streets while passing the 80%
limit. SAM may outline the whole neighbourhood. Building has no colour check,
maximum scoring can join overlapping masks, and closing can bridge narrow
gaps. The minimum size filter cannot split a large region. The final raster
cannot tell us which boxes or masks caused it. Inspect per-tile detections
and scores before and after cleanup in a later investigation. Treat individual
building separation as a separate question when assessing seam improvements.

## Reproduce from the project root (PowerShell)

Use the project Python from README setup. If installed elsewhere set `$py`
to that environment's interpreter. These read-only checks print the current
tile plan and historical raster SHA-256, area rows, longest runs and city
component dimensions. They require no model download.

```powershell
$py = '.\venv\Scripts\python.exe'
& $py tile_edge_baseline.py city
& $py tile_edge_baseline.py village
```

For fresh runs, obtain both untouched originals and keep them outside Git.
The example uses Downloads. Validate the source with its provider. Filename,
dimensions and band count alone cannot guarantee identity. Use an unchanged
classifier and config at the recorded revision. Check any differences before
comparing. Class order comes from each saved classes CSV.

```powershell
git rev-parse HEAD
git diff d5245fb7fd5141089301d3f6e169e70a5c986819 -- classify.py config.yaml landcover
& $py tile_edge_baseline.py city --original "$HOME\Downloads\gisImage.jfif"
& $py tile_edge_baseline.py village --original "$HOME\Downloads\plot_3782_plot_images_1.jfif"
```

The helper runs `classify.py --method ai` with the original image, a unique
output directory and the following explicit prompts in class ID order.

- City uses `--prompt "road, building, forest, grass"`.
- Village uses `--prompt "forest, grass, road"`.

The helper prints an ignored `outputs/phase2/tile-edges/<UTC timestamp>/<case>/`
directory. Keep the whole folder, including the TIFF, PNG, both CSVs, GeoPackage,
styles, combined stdout/stderr in `execution.log` and `run.json`. Leave earlier
runs intact. A verified run requires exit code zero, a preview and consistent
raster dimensions and CSV counts. Check the log for the model, device, tile
count and download activity. The JSON records input and raster hashes, Git SHA,
pipeline changes, command, config, tile coordinates, environment and measurements.
It contains local paths. Keep it private when sharing summaries.

Local inspection machine on 2027-01-01 used Windows 11, Intel Core i3-1215U,
8 logical CPUs visible, Python 3.12.16, torch 2.15.0+cpu, no CUDA, segment-geospatial
1.4.2, groundingdino-py 0.4.0, sam2 1.1.0 and transformers 4.57.6.
The project model folder was empty. Allow network access for first use.
Elapsed seconds cover the classifier subprocess including startup, model load,
any downloads and output writes. Keep first-download runs separate and repeat
with cached weights for timing comparisons on the same machine.

**Pending for both images** — record original hashes, actual device, times and
fresh area tables from verified runs. Compare overlays at the listed boundaries
and elsewhere. Save review notes with pixel coordinates beside each run and
summarise them here before changing the algorithm. Check whether shorter seams
come at the cost of missed roads, roofs or fields.
