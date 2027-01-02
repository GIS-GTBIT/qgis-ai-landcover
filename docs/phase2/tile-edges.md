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

## Stage 6B · AI configuration experiments

The samples are separate scenes. Neither replaces the original city or village.
The historical maps above are excluded from every controlled comparison.
Stage 6B keeps the existing tile generator, maximum-score merge, cleanup,
hybrid water rule and default YAML. It adds optional observation of detections.

### Reproduction

Use the project environment and run one case at a time with the same machine
and cached weights. The first model load may require internet access. On a
new installation first warm the cache by running one variant separately.
Once the weights are available, these PowerShell commands use offline mode.

```powershell
$py = '.\venv\Scripts\python.exe'
$env:HF_HUB_OFFLINE = '1'
& $py tile_edge_experiments.py sample --plan
& $py tile_edge_experiments.py satellite
& $py tile_edge_experiments.py sample
# Only when the original sources are available
& $py tile_edge_experiments.py city --original "$HOME\Downloads\gisImage.jfif"
& $py tile_edge_experiments.py village --original "$HOME\Downloads\plot_3782_plot_images_1.jfif"
```

Use `--variants baseline C` for just the building pair or `--plan` to print
configurations, class IDs and tile coordinates without inference. The two
sample cases use repository files only. City and village require the original
names, dimensions and RGB bands. Verify provenance independently.

| Run | Single change from the comparison baseline |
|---|---|
| default | Separate unchanged YAML run with the default prompt for samples or the historical class order for originals |
| baseline | Unmodified settings with building included |
| A | Maximum box area fraction 0.8 → 0.4 for **every** class |
| B | Tile size 640 → 1024 px |
| C | Building phrase `building roof` → `house roof` |
| D64, D192, D256 | Requested overlap 128 → 64, 192 or 256 px respectively |

On samples the default IDs are 1 road, 2 waterbody and 3 forest. All controlled
runs append 4 building. City keeps its four original classes, so default and
baseline repeat the same configuration. Village appends building as ID 4
for the comparisons. ID 0 always denotes unclassified. Only compare A–D to
the building-inclusive baseline for that image.

Each invocation creates `outputs/phase2/experiments/<UTC timestamp>/<case>/`.
Keep the parent comparison CSV and every variant directory. Each contains
a JSON manifest with SHA-256 input and source hashes, Git HEAD and local
changes, effective settings and class definitions, model information, host,
tile windows, command and paths. The classifier writes its normal output
files. The combined execution log includes model device, tile progress and
diagnostics. Times measure the classifier subprocess from launch through
exit, including imports, model loading, diagnostics and export. Analysis of
saved files is outside the timer. Failed runs retain their logs. Re-run
failed variants in a fresh directory after checking the cause.

### Reading measurements

- The CSV reports raw pixel counts and the largest 4-connected building
  component. A blank building cell means the class was omitted. Zero means
  it was requested and absent.
- The Stage 6A all-image runs of label changes remain in the JSON. The new
  horizontal and vertical seam columns restrict that calculation to internal
  tile starts and ends. Blank means no boundary exists in that direction.
  Zero means a boundary exists with no label change. A real straight road
  can also trigger this measure.
- The runner sets `LANDCOVER_BOX_LOG=1` only in the child process. Each
  `BOXES` JSON line records a tile and phrase. Box x and y are local to that
  window. Width and height are in pixels. Fraction uses the actual window
  area. Confidence is from the detector. Mask size counts positive pixels
  before colour checks, merging and cleanup. Oversize boxes never reach SAM
  and have null mask size. A detector miss produces an empty box list.
  Overlapping mask areas cannot be summed as unique ground area.
- To investigate oversized boxes, compare building detections with fractions
  in (0.4, 0.8] against smaller detections in the same baseline. Check A for
  the corresponding rejections, lost roofs and changes to competing classes.
  A correlation with component size alone cannot establish which detection
  supplied each winning pixel.

### Geometry check

| Image | Baseline origins by axis (px) | A, C | B | D64 / D192 / D256 |
|---|---|---:|---:|---:|
| sample.jpg.jpeg, 1024 × 768 | x 0,384 and y 0,128 | 4 | 1 | 4 / 4 / 4 |
| satellite.png, 515 × 313 | x 0 and y 0 | 1 | 1 | 1 / 1 / 1 |
| City, dimensions only | See Stage 6A | 6 | 2 | 4 / 6 / 6 |
| Village, dimensions only | See Stage 6A | 6 | 2 | 6 / 8 / 8 |

The table counts windows from `make_tiles`. For both samples D produces
exactly the baseline coordinates. In the larger sample the actual overlaps
are 256 horizontally and 512 vertically because the final windows touch
the far edges. Varying the requested overlap leaves no geometric contrast
on either sample. B naturally yields a single window on each sample through
the existing tiler. Neither sample tests B across an internal boundary.

### Measured results · 2 January 2027

Git HEAD `34ded501050c74e2497eda63c4f83add30ed8909` with local 6B instrumentation.
Each run records the working source hashes. All runs used the same CPU host
and software described in 6A, cached GroundingDINO Swin-B, BERT and SAM 2
Hiera Tiny, with the network disabled for model lookup. Local series IDs
under `outputs/phase2/experiments/` use UTC.

| Case | Series | Input SHA-256 |
|---|---|---|
| satellite.png | `20270101T200940400103Z/satellite` | `8fc06f0c436607fc0283635f73ed32a58ec80e17f77a5c9637dfcf1f5c06c909` |
| sample.jpg.jpeg | `20270101T203730505573Z/sample` | `97f77352ed1e3dd8df46054bcdee0ba9d4471eafc2f46944cda982df031db014` |

One observation per setting. Times include process startup and varied even
for identical windows. H/V means longest horizontal/vertical candidate seam
in pixels. Largest refers to a single building component. All class areas
are pixels. A dash means the class or the internal boundary was absent.

#### satellite

| Run | Seconds | Tiles | H/V | Largest | Building | Road | Water | Forest | Unclassified |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| default | 167.343 | 1 | - | - | - | 18601 | 16399 | 9713 | 116482 |
| baseline | 161.992 | 1 | - | 0 | 0 | 18601 | 16399 | 9713 | 116482 |
| A | 158.528 | 1 | - | 0 | 0 | 18601 | 16399 | 9713 | 116482 |
| B | 151.583 | 1 | - | 0 | 0 | 18601 | 16399 | 9713 | 116482 |
| C | 220.317 | 1 | - | 2706 | 2706 | 16407 | 15979 | 9713 | 116390 |
| D64 | 257.795 | 1 | - | 0 | 0 | 18601 | 16399 | 9713 | 116482 |
| D192 | 270.683 | 1 | - | 0 | 0 | 18601 | 16399 | 9713 | 116482 |
| D256 | 273.053 | 1 | - | 0 | 0 | 18601 | 16399 | 9713 | 116482 |

#### sample

| Run | Seconds | Tiles | H/V | Largest | Building | Road | Water | Forest | Unclassified |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| default | 592.944 | 4 | 2/24 | - | - | 94205 | 653 | 231822 | 459752 |
| baseline | 351.442 | 4 | 2/24 | 19719 | 35745 | 88173 | 653 | 231822 | 430039 |
| A | 400.205 | 4 | 73/25 | 19719 | 35745 | 87994 | 653 | 157969 | 504071 |
| B | 137.863 | 1 | - | 19842 | 29823 | 50378 | 653 | 231739 | 473839 |
| C | 395.723 | 4 | 2/24 | 19815 | 39687 | 88172 | 653 | 231822 | 426098 |
| D64 | 389.413 | 4 | 2/24 | 19719 | 35745 | 88173 | 653 | 231822 | 430039 |
| D192 | 392.146 | 4 | 2/24 | 19719 | 35745 | 88173 | 653 | 231822 | 430039 |
| D256 | 394.04 | 4 | 2/24 | 19719 | 35745 | 88173 | 653 | 231822 | 430039 |

### What changed and what to keep

- **A, box limit.** On sample, all 16 baseline building detections covered
  at most 9.81% of their tile. The largest box in tile 2 yielded a 19,554 px
  mask at confidence 0.431. The biggest final component starts at (547,161)
  and spans 228 × 163 px. Lowering the limit left **every building pixel
  unchanged**. It rejected a 41.42% road box in tile 1 and a 56.54% tree
  box in tile 3 (baseline masks 6,608 and 189,828 px). Forest lost 73,853 px
  and road lost 179 px. The overlay shows a new cut across woodland at
  y=640, x in [3,76). Keep 0.8. The samples give no evidence that boxes
  between 40% and 80% caused their large building masks. The original city
  block remains unexplained without fresh detections.
- **B, larger windows.** The sample took 137.863 s compared with 351.442 s
  for baseline. The preview retains the motorway, but loses local roads and
  smaller roofs. Road falls by 37,795 px and building by 5,922 px. Consider
  1024 for a quick overview only. One window cannot demonstrate better
  stitching. Keep 640 for now.
- **C, prompt.** Sample gains 3,942 building pixels overall, including a
  plausible roof at upper left and a questionable patch around a pool right
  of centre. Many homes under the lower tree canopy remain unlabelled as
  buildings. The satellite baseline's sole building box (99.97%, confidence
  0.530) was already rejected. The alternative also rejected a near-total
  box but accepted a 3.10% box at confidence 0.252. Its 2,711 px mask became
  a 2,706 px component over the pier at (414,253), including possible paving.
  Most residential roofs are still missed. Water also appears over rooftops
  at upper right in both previews. Retain `building roof` pending labelled
  evaluation. These observations are visual hypotheses, not accuracy scores.
- **D, overlap.** All six D rasters match the corresponding four-class
  baseline pixel for pixel. Keep 128 until tested on different window grids.
  The satellite A and B rasters also match its baseline exactly. Variations
  in timing on identical grids preclude a reliable overlap speed ranking.
- **Next.** The tooling is ready for Stage 6C comparisons. All 16 sample runs
  passed manifest, source, tile-log, raster and CSV checks. Both complete
  original-image series remain blocked by the missing JFIFs. Capture them
  on this version before evaluating a new algorithm against those scenes.
  Include a larger image where several overlap values move internal borders.
  Independent reference labels are still needed for accuracy.

## Stage 6C

### Choosing the spacing

`tiling.spacing` defaults to `legacy` in the shipped YAML and when the key is
absent. The original four positional arguments of `make_tiles` still work.
The optional fifth argument accepts `legacy` or `even`. Invalid values fail
before model loading. Both modes keep the same RGB inputs, AI prompts,
thresholds, water rule, score merging and cleanup.

The generator handles rows and columns independently. Clamp tile size S to
at least 64 and overlap O to [0, floor(S/2)]. A dimension L at most S has
one clipped window starting at zero. Otherwise set the maximum step to
S − O and the span to L − S.

- **Legacy** takes full steps from zero, then adds the last possible start.
  The last move may be only a few pixels.
- **Even** takes the smallest possible number of intervals
  `n = ceil(span / (S − O))`. Origin i is `floor(i × span / n)` for
  i from 0 through n. Integer division gives exact endpoints and avoids
  accumulating rounding error. For the city width this gives two intervals
  over 521 px and an interior origin at floor(521/2) = 260.

Every step is the floor or ceiling of span/n. The smallest step is at
least one because n never exceeds the positive integer span. The largest
is at most S − O, preserving the minimum overlap. The last tile ends at L.
Combining the ordered row and column lists covers the image without gaps,
duplicates or out-of-bounds windows. Rows are visited top to bottom and
columns left to right. Both algorithms use the same number of windows.

### Geometry from known dimensions

The following values come from the generator with 640 px tiles and 128 px
requested overlap. The city and village rows require no image data.
Combine every x with every y to obtain all top-left coordinates.

| Scene and mode | x origins | x steps | x overlaps | y origins | y overlap | Tiles |
|---|---|---|---|---|---:|---:|
| City legacy | 0, 512, 521 | 512, 9 | 128, 631 | 0, 159 | 481 | 6 |
| City even | 0, 260, 521 | 260, 261 | 380, 379 | 0, 159 | 481 | 6 |
| Village legacy | 0, 512, 1016 | 512, 504 | 128, 136 | 0, 215 | 425 | 6 |
| Village even | 0, 508, 1016 | 508, 508 | 132, 132 | 0, 215 | 425 | 6 |
| sample.jpg.jpeg, both | 0, 384 | 384 | 256 | 0, 128 | 512 | 4 |
| satellite.png, both | 0 | — | — | 0 | — | 1 |

Repeated pixels are distinct positions covered by at least two windows.
Extra visits count every visit after the first, per search phrase.
Peak coverage is the maximum number of tiles visiting any one pixel.
The runner counts interval endpoints on each axis and multiplies the
single-coverage lengths to find the number of pixels visited just once.
The following counts are equal between modes for these dimensions.

| Scene | Repeated pixels | Extra visits | Peak coverage |
|---|---:|---:|---:|
| City | 761,961 | 1,529,961 | 6 |
| Village | 817,320 | 1,041,720 | 4 |
| sample.jpg.jpeg | 589,824 | 851,968 | 4 |
| satellite.png | 0 | 0 | 1 |

Even spacing redistributes work. It reduces the largest horizontal overlap
in the city by 251 px while retaining all six windows. There is no reason
to expect fewer detector calls from this change alone.

### Reproduce in PowerShell

```powershell
$py = '.\venv\Scripts\python.exe'
# Geometry only, no weights or JFIF files needed
& $py tile_edge_experiments.py city --geometry
& $py tile_edge_experiments.py village --geometry

# Inspect a plan alongside the unchanged historical data
& $py tile_edge_baseline.py city --spacing even

# Ordinary one-run CLI override, separate output folders
.\classify.bat samples\sample.jpg.jpeg --set "tiling.spacing=legacy" --out outputs\demo_legacy
.\classify.bat samples\sample.jpg.jpeg --set "tiling.spacing=even" --out outputs\demo_even

# Matched runs including the building class
& $py tile_edge_experiments.py satellite --variants legacy even
& $py tile_edge_experiments.py sample --variants legacy even

# Once the original JFIFs are available
& $py tile_edge_experiments.py city --original "$HOME\Downloads\gisImage.jfif" --variants legacy even
& $py tile_edge_experiments.py village --original "$HOME\Downloads\plot_3782_plot_images_1.jfif" --variants legacy even
```

The baseline helper also forwards `--spacing` to fresh `--original` runs.
Without `--original` its measurements always describe the old saved raster,
regardless of which new layout is printed. Omitting `--variants` on the
experiment runner retains the eight Stage 6B runs. Add `--plan` to inspect
a pair before inference. The runner verifies the logged window, class and
phrase for each AI call against the plan and keeps the Stage 6B output
structure. The JSON and comparison CSV include per-axis origins, actual
overlaps, minimum and maximum step, and coverage statistics. A single
window on an axis has no step or internal boundary there.

### Validation on 2 January 2027

The eight-step self-check passed, including 16 language, 8 post-processing,
6 experiment and 7 tiling tests, plus the Classic export check. Simulating
each new suite failing in the batch logic produced exit code 1. A separate
axis sweep checked 65,536 combinations of lengths 1–4096, four tile sizes
and four overlaps. Both baseline-helper plans matched the corresponding
experiment layouts for the city and village. Automated tests use no weights.

Four fresh AI runs used HEAD `5a9a61965e1205faa3f0b2573232ffc22e640826`
plus local Stage 6C changes. Each pair matched on input SHA-256 (same files
as Stage 6B), working source hashes, class IDs, model cache revisions,
hardware and every setting except spacing. The AI used GroundingDINO
Swin-B and SAM 2 Hiera Tiny on the Intel i3-1215U CPU with cached weights.
The class order was road, waterbody, forest, building. The runner checked
each logged window against the planned grid.

| Sample | Spacing | Seconds | Tiles | Seam H/V (px) | Largest building (px) |
|---|---|---:|---:|---|---:|
| satellite.png | legacy | 135.597 | 1 | — | 0 |
| satellite.png | even | 132.430 | 1 | — | 0 |
| sample.jpg.jpeg | legacy | 329.441 | 4 | 2 / 24 | 19,719 |
| sample.jpg.jpeg | even | 338.535 | 4 | 2 / 24 | 19,719 |

Local series under `outputs/phase2/experiments/` are
`20270101T214206963962Z/satellite` and `20270101T214638152728Z/sample`.
Each pair had zero differing raster pixels. This is a compatibility check.
Neither sample has an interior tile origin that can move. Each timing is
a single process run including startup and exports, with other local work
during testing. These timings establish no speed advantage. The seam
measurements cannot establish accuracy.

**Pending** — Both original JFIFs are still unavailable. Only their grid
geometry has been evaluated in 6C. Compare both modes on those images,
check new and old boundary locations against the photos, and review lost
objects and merged buildings. Keep legacy as the default. The comparison
tools and regression suite are ready for Stage 6D work. Full-image inference
and edge reconciliation remain outside this stage.

## Stage 6D

### Optional whole-image context

The default is still legacy spacing, 640 px tiles, 128 px overlap, maximum box
fraction 0.8 and tiled inference alone. Older configuration files can omit
the new section. The following settings belong under the existing `ai` key.

```yaml
ai:
  full_image:
    enabled: false
    max_dimension: 1024
```

Use a boolean and a positive integer. Both are checked before model loading.
1024 px is an initial memory-conscious trial. Its accuracy and memory cost
on larger scenes need measurement. Classic ignores this option.

1. Run the usual tiles. Keep the maximum confidence per class at each pixel.
   Save which pixels have any positive AI score across all classes.
2. Skip the extra pass if disabled or if the image fits in one tile. Otherwise
   use the same loaded LangSAM, class IDs, phrases, thresholds and box filter.
   Scale the longest side down to the limit if needed, rounding the other
   side to the nearest pixel (minimum one). Use area averaging for RGB and
   colour-check coverage so that a partially matching pixel contributes
   proportionally. Apply the usual colour test to each detection.
3. Project each phrase's score map to the source grid by nearest neighbour.
   This copies existing scores, including zeros, without a positive halo.
   For each four-connected region of positive scores, require tiled evidence
   for that class on at least 10% of its pixels. This experimental support
   rule rejects isolated guesses and limits growth from tiny overlaps.
   It uses the original tiled evidence, even when a class has several phrases.
4. Only fill pixels empty in **every** tiled class. Take the maximum within
   a class and leave competition between classes to the usual score merge.
   No scores are added together. Apply the extra water colour rule once,
   then use unchanged cleanup, class merging and export on the source grid.
   The protection applies to raw tiled scores. Cleanup can still change
   final labels, and a connected full mask can still bridge distinct objects.

This approach can miss features absent from all tiles. A weak tiled detection
can also block a better full-image prediction. Downsampling may lose narrow
features. No neighbouring-tile reconciliation is included.

The extra cost is one detector call per phrase, plus SAM work on accepted
boxes. Progress counts both passes. The input limit bounds the scene sent
to LangSAM. Internally the models may rescale it again. The original RGB,
class scores and colour checks remain in memory. Fusion processes one phrase
at a time but still needs original-size temporary arrays, including a boolean
occupancy map, float32 projected scores and integer component labels.
Peak memory depends on scene size and detections. It was not profiled.

### Reproduce in PowerShell

```powershell
$py = '.\venv\Scripts\python.exe'
.\classify.bat samples\sample.jpg.jpeg --method ai --set "ai.full_image.enabled=true" --out outputs\hybrid
$modes = 'legacy','legacy-full','even','even-full'
& $py tile_edge_experiments.py sample --variants $modes --plan
& $py tile_edge_experiments.py sample --variants $modes
& $py tile_edge_experiments.py satellite --variants $modes
# Once both originals are available
& $py tile_edge_experiments.py city --original "$HOME\Downloads\gisImage.jfif" --variants $modes
& $py tile_edge_experiments.py village --original "$HOME\Downloads\plot_3782_plot_images_1.jfif" --variants $modes
```

Compare each spacing with its own `-full` variant to isolate context.
Compare the two tiled variants or the two full variants to isolate spacing.
Omitting `--variants` still selects the Stage 6B suite. As in Stage 6C,
each matched run includes building. The manifest includes effective settings,
input and source hashes, the command, model revisions and output measurements.
The runner checks ordered tile windows and separate full-image dimensions,
class IDs, phrases, status and detector counts. Missing or extra calls fail verification.

`FULL_IMAGE` reports the original and inference sizes in width × height order,
the skip reason (`disabled` or `single_tile`) or a plan followed by completion.
An exception in the extra pass logs failure and aborts classification.
`TILED` and the completion event report pass seconds excluding model load.
`FULL_MASK` records accepted mask counts and peak scores. `FUSION` reports
per-class additions before class competition, so these counts can overlap.
With `LANDCOVER_BOX_LOG=1` the runner also gets `BOXES` for tiles and
`FULL_BOXES` in full-pass inference coordinates. `AI_COVERAGE` counts the
union of AI masks after fusion, before colour additions and cleanup.

### Provisional sample results · 2 January 2027

The nine-step self-check passed with 16 language, 8 post-processing, 6 experiment,
7 tiling and 11 new offline hybrid checks plus the Classic export. Synthetic tests
cover reduced landscape and portrait masks, a georeferenced raster round trip,
invalid settings, failure reporting, water and mismatched diagnostics.

Eight cached CPU runs passed on HEAD `f7cacfa26b6253094be2129db394849c64c6c142`
with working Stage 6D changes. Local series under `outputs/phase2/experiments/`
are `20270102T075934371358Z/sample` and `20270102T082719412226Z/satellite`.
Within each scene the input, source hashes, model revisions, hardware, classes
and tile windows matched across runs. Both tiled-only GeoTIFFs per scene
matched their Stage 6C SHA-256 hashes. Each time includes startup and exports.
AI coverage, candidate boundary runs H/V and largest building are in pixels.

| Scene | Mode | Seconds | Calls | AI coverage | H/V | Largest building |
|---|---|---:|---:|---:|---|---:|
| sample 1024 × 768 | legacy | 360.692 | 20 | 357910 | 2/24 | 19719 |
| sample | legacy-full | 571.799 | 25 | 372501 | 6/24 | 20067 |
| sample | even | 341.528 | 20 | 357910 | 2/24 | 19719 |
| sample | even-full | 385.000 | 25 | 372501 | 6/24 | 20067 |
| satellite 515 × 313 | legacy | 127.455 | 5 | 44969 | — | 0 |
| satellite | legacy-full | 215.023 | 5 | 44969 | — | 0 |
| satellite | even | 198.940 | 5 | 44969 | — | 0 |
| satellite | even-full | 202.942 | 5 | 44969 | — | 0 |

Final class areas in pixels were identical across spacing modes.

| Scene and effective pass | Road | Waterbody | Forest | Building | Unclassified |
|---|---:|---:|---:|---:|---:|
| sample tiled | 88173 | 653 | 231822 | 35745 | 430039 |
| sample hybrid | 89929 | 653 | 244352 | 36293 | 415205 |
| satellite all four | 18601 | 16399 | 9713 | 0 | 116482 |

The four-tile sample used full resolution. The extra pass alone took 86.94 s
with legacy and 88.18 s with even spacing. Total runtimes varied considerably,
including on the single-tile control where both enabled runs logged `single_tile`
and all four rasters matched. One run per setting cannot establish a speed ranking.

Fusion added 14,591 unique AI pixels. After cleanup, 14,834 unclassified pixels
gained labels and two road pixels changed to forest at zero-based (765,546) and
(765,547). No labelled pixels became unclassified. The horizontal candidate
grew to six pixels at row 640 and the largest building grew by 348 pixels.
These measurements give no evidence of fewer seams or better accuracy.
Neither scene tests moving internal origins or real-model downsampling.
Keep hybrid inference off by default.

## Stage 6E

### Confidence reconciliation

The feature is off by default. Under the existing `ai` key use

```yaml
ai:
  edge_reconciliation:
    enabled: false
```

The only setting is a boolean. Missing settings preserve Stage 6D. Unknown
keys and malformed values fail before loading LangSAM. A one-run override
works with either spacing and with or without the Stage 6D full-image pass.

```powershell
.\classify.bat samples\sample.jpg.jpeg --method ai --set "ai.edge_reconciliation.enabled=true" --out outputs\test_edges
```

1. Derive strips from actual tile origins and ends. Keep up to eight pixels
   inward from an internal side only where another window extends past that
   side and covers the pixel. Exclude the outermost image rows and columns.
   Even a requested overlap of zero can leave a shared strip when the last
   tile shifts to fit. A single tile or a grid without shared margins skips
   adjustment.
2. For each class and pixel, take the maximum across accepted phrases within
   each tile. Write the usual maximum to the class map. Keep the second
   highest tile score on the strips, including ties. Two phrases from the
   same tile cannot confirm each other.
3. Run optional Stage 6D gap filling as before. A positive projected detection
   for the same class also protects a lone tiled prediction from a discount.
   A full-image observation cannot supply a second tile vote.
4. Adjust strip scores, then run the existing water colour addition once,
   cleanup, class competition, polygon generation and raster and CSV exports.
   The input grid, coordinates and detector calls stay unchanged.

For class c at pixel p let m and q be the two highest tiled scores, using
zero for missing observations. Let d be the smallest distance in pixels
from a positive tile observation to its eligible side, zero at that side.
Set w = max(0, 1 − d/8), or zero when no positive view has an eligible side.
The update for a positive tiled prediction is

| Evidence | Updated score |
|---|---|
| q > 0 | m + 0.1 w q (1 − m) |
| q = 0, matching full-image prediction | m |
| q = 0, no full support | m − 0.1 w m (1 − m) |

Because 0 ≤ q ≤ m ≤ 1 and m(1 − m) ≤ 0.25, the change is at most
0.025 in either direction. Scores are clipped to [0, 1]. The eight-pixel
width and 0.1 coefficient are experimental choices. They keep effects local
and limit how far confidence can move. Shared mask pixels reinforce a class
without drawing a connection across gaps. If different tiles favour different
classes, each class follows the same rule independently. A prediction from a
tile interior can win a close contest with an unsupported edge prediction.
Strong disagreement can remain unresolved.

Reconciliation preserves the positive support of each class. It cannot fill
an empty gap or remove a seam where no alternative class competes. Cleanup
and final class competition can still alter labels or remove small objects.
Agreement can reinforce a shared error, especially for nearly identical views.

### Controlled sample runs

```powershell
$py = '.\venv\Scripts\python.exe'
$modes = 'legacy','even','even-full','even-edge','even-full-edge'
& $py tile_edge_experiments.py sample --variants $modes --plan
& $py tile_edge_experiments.py sample --variants $modes
& $py tile_edge_experiments.py satellite --variants $modes
```

Compare legacy with even for spacing, even with even-edge for reconciliation
alone, and even-full with even-full-edge for reconciliation with context.
Compare even-edge with even-full-edge for the effect of adding context.
The Stage 6B default suite and earlier named variants remain available.

The runner verifies the expected `EDGES` status alongside tile and full-image
diagnostics. In `run.json` and `comparison.csv`, strip and conflict counts
are unique pixels. Conflict means that at least two nonempty tile winners
differ. Agreement counts class-pixel pairs with two positive tile scores.
It can coexist with a conflict. Increased and reduced counts use class-pixel
pairs too. Regions count four-connected areas of changed confidence separately
per class. The manifest records per-class net and largest absolute changes.
Skipped runs have no reconciliation measurements.

No extra detector calls are made. For S shared strip pixels and C classes,
the persistent strip arrays use approximately (13 + 5C)S bytes on a 64-bit
installation, plus axis tables, temporary indexing arrays and tile scratch
space. No stack of full-resolution tile scores is retained. Counting regions
temporarily uses an image-sized byte mask and integer labels for one class
at a time. Peak RAM was not measured. The `EDGES` timer covers final adjustments
and counting. Tile observation and full-image support are timed in those passes.

### Stage 6E provisional measurements · 2 January 2027

The ten-step self-check passed with 16 language, 8 post-processing, 6 experiment,
7 tiling, 11 full-image and 16 reconciliation tests plus a Classic export.
A separate dense reference check across 160 randomized synthetic grids exposed
an early error where a nearly coincident tile could count on the wrong side.
The corrected implementation passed all 160 comparisons and a dedicated
regression test. The runner stopped the initial series on a source change.
Only fresh runs with the corrected code are included below.

Local CPU runs used cached weights on HEAD `1dcda2f` plus the Stage 6E changes.
The four-tile series is in `outputs/phase2/experiments/20270102T091341831203Z/sample`.
The image is 1024 × 768. H/V are longest candidate changes at tile boundaries.
The largest building and final class areas are in pixels.

| Mode | Seconds | Calls | H/V | Largest building | Road | Waterbody | Forest | Building | Unclassified |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|
| legacy | 291.242 | 20 | 2/24 | 19719 | 88173 | 653 | 231822 | 35745 | 430039 |
| even | 294.864 | 20 | 2/24 | 19719 | 88173 | 653 | 231822 | 35745 | 430039 |
| even-full | 524.150 | 25 | 6/24 | 20067 | 89929 | 653 | 244352 | 36293 | 415205 |
| even-edge | 466.386 | 20 | 2/24 | 19719 | 88181 | 653 | 231814 | 35745 | 430039 |
| even-full-edge | 528.457 | 25 | 6/24 | 20067 | 89937 | 653 | 244344 | 36293 | 415205 |

Both enabled runs examined 28,352 strip pixels. Tile winners conflicted on
130 pixels. There were 11,138 same-class agreements, with 10,520 increases.
Without full-image context 721 scores decreased across the strips, with 55
changed regions overall. With context 424 decreased and 63 regions changed.
Full-image support protected 297 scores. The maximum absolute change was
0.024452 in both runs. Final adjustment and counting took about 0.014 s each.
Total runtimes include model loading and exports. They varied substantially
and single runs cannot isolate total reconciliation overhead.

AI coverage stayed at 357,910 pixels without context and 372,501 with context.
In each matched comparison eight final pixels changed from forest to road.
No candidate seam shortened and the largest building did not change.
Neither sample exercises a spacing change. No accuracy gain can be inferred.

The 515 × 313 single-tile control is in
`outputs/phase2/experiments/20270102T094851128219Z/satellite`.
In table order, elapsed seconds were 204.704, 200.770, 211.874, 202.871 and
175.687. All five runs made five detector calls. Both optional passes logged
`single_tile` when requested. All five GeoTIFF hashes matched. The AI masks
covered 44,969 pixels. Final counts were 18,601 road, 16,399 waterbody,
9,713 forest, zero building and 116,482 unclassified. There were no internal
boundaries or building components.

All ten records passed verification. Per scene, source and image hashes,
classes, model revisions and windows matched across the five runs. Each
edge comparison changed only the reconciliation switch. All six controls
with reconciliation disabled matched the corresponding Stage 6D GeoTIFFs
byte for byte. Keep reconciliation off pending Stage 6G validation.

### Stage 6G postponed validation

- [ ] At Stage 6G, obtain and verify the untouched city and village JFIFs.
- [ ] Stage 6A — capture fresh original baselines and preserve maps, hashes and logs.
- [ ] Stage 6B — run the configuration experiments on both originals.
- [ ] Stage 6C — compare legacy and even spacing on both originals.
- [ ] Stage 6D — run all four variants on both originals. Inspect old and new
      boundaries, missing objects and joined roofs against the photos.
- [ ] Stage 6E — compare all five modes on both originals. Inspect changes at
      internal sides, the outer perimeter, isolated roofs, roads and real boundaries.
- [ ] Collect Atharv's per-class accuracy measurements against reference labels.
- [ ] Manually test both QGIS tools, progress, layer alignment and outputs (TESTING.md Part E).
