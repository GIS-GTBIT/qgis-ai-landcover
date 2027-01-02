# Changelog

Newest first. Each entry says what changed, why, which files, and what is next.

## 2027-01-02 - Phase 2, Feature 6, Stage 6E edge reconciliation

- Added optional confidence adjustments in `landcover/edge_reconciliation.py`.
  Integrated them in `landcover/ai_segment.py` and `config.yaml` to limit the
  influence of unsupported internal-edge predictions. Defaults are unchanged.
- Added matched runs and agreement, conflict and adjustment diagnostics in
  `tile_edge_experiments.py`. See [Stage 6E](docs/phase2/tile-edges.md#stage-6e)
  for measurements. Candidate seam lengths did not improve on the four-tile sample.
- Added `tests/test_edge_reconciliation.py` and updated `self_check.bat`, `TESTING.md`
  and `docs/STATUS.md`. All 64 automated checks and the Classic export passed.
- Next, review for Stage 6F. Original-image experiments remain postponed to Stage 6G.

## 2027-01-02 - Phase 2, Feature 6, Stage 6D hybrid inference

- Added optional whole-scene context in `config.yaml` and `landcover/ai_segment.py`.
  It fills supported gaps while preserving tiled scores. Legacy tiling remains the default.
- Extended `tile_edge_experiments.py` with matched hybrid runs, separate full-image diagnostics,
  window verification and AI mask coverage. See [Stage 6D](docs/phase2/tile-edges.md#stage-6d)
  for provisional sample results and limitations.
- Added `tests/test_full_image_inference.py` to `self_check.bat`. All 48 checks and the Classic
  export passed. Updated `TESTING.md` and `docs/STATUS.md`.
- Next, validate against the original city and village images, measure accuracy and check
  both QGIS tools. Neighbouring-tile reconciliation remains for Stage 6E.

## 2027-01-02 - Phase 2, Feature 6, Stage 6C tile spacing

- Added opt-in `even` spacing to distribute overlap more uniformly. Kept `legacy` as the default
  in `config.yaml`, `landcover/tiling.py` and the AI path in `landcover/ai_segment.py`.
- Updated `tile_edge_baseline.py` and `tile_edge_experiments.py` to reproduce layouts, measure
  repeated coverage and check the classifier's actual windows against each experiment plan.
- Added `tests/test_tiling.py`, expanded `tests/test_tile_edge_experiments.py` and integrated
  both suites in `self_check.bat`. Updated `TESTING.md`, `docs/STATUS.md` and
  [the experiment guide](docs/phase2/tile-edges.md#stage-6c).
- Next, compare both modes on the missing original city and village images before considering
  a default change.

## 2027-01-02 - Phase 2, Feature 6, Stage 6B configuration experiments

- Added `tile_edge_experiments.py`, reused `tile_edge_baseline.py` for boundary measurements
  and added optional box and mask logs in `landcover/ai_segment.py` to investigate building blocks.
- Recorded 16 fresh sample runs in [the experiment guide](docs/phase2/tile-edges.md) and updated
  `docs/STATUS.md`. Added offline checks in `tests/test_tile_edge_experiments.py`.
- Kept defaults and tiling unchanged. Next, run the original scenes when available and compare
  on images where requested overlap changes the tile grid.

## 2027-01-01 - Phase 2, Feature 6, Stage 6A baseline analysis

- Documented the AI pipeline, overlapping windows and possible causes of large building regions.
  Checked the historical city and village area counts and measured straight edges to guide later comparisons.
- Added a read-only example check and a separate AI capture command that preserves each run.
  Classification, tiling and saved examples are unchanged.
- Files changed include `tile_edge_baseline.py`, [the baseline guide](docs/phase2/tile-edges.md),
  `docs/STATUS.md` and `CHANGELOG.md`.
- Next, obtain both missing original JFIFs and record fresh runs before testing fixes.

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
