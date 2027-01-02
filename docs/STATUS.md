# Project status

Last update: 2027-01-02

**Goal now:** land-cover mapping. Colour in what is on the ground (road, water, forest, building...)
in a satellite or drone image, and measure it, inside QGIS.

**Later idea, not confirmed yet:** flood-risk mapping.

## Done

- The whole tool works: image -> AI -> coloured map, polygons, area table and preview -> QGIS.
- Three ways to use it: `classify.bat`, plain-English `ask.bat`, and two QGIS Toolbox tools.
- **Phase 1 (basic fixes), 2026-12-31:**
  - Notes files, `.gitignore`, and temporary files and the zip no longer tracked by Git.
  - Installing on a new computer works again. Tested with a real install in an empty folder.
  - No fixed personal paths in the code. `local_path.txt` says where the AI install is.
  - Tiny leftover pieces and broken polygons are gone.
  - AI is the main method. Colour rules ("Classic") stay as a helper and quick test mode.

## In progress

- Phase 2, Feature 6, branch `feature-tile-edges`. [Stage 6D](phase2/tile-edges.md#stage-6d)
  adds an experimental full-image pass for gaps in tiled predictions. It is off by default.
  Legacy spacing remains active. The nine-step self-check passed with 48 automated checks
  and a Classic export. Neither sample changes grid between spacing modes.
  Eight AI runs verified. The single-tile control stayed identical. On the larger sample
  the longest horizontal boundary change grew from 2 to 6 pixels with hybrid enabled.
  No seam or accuracy improvement has been established.
- Still to check by hand: both tools inside the real QGIS window (`TESTING.md`, Part E).
  They were only tested with QGIS's own Python, without the window.

## Known problems

| Problem | What it means |
|---|---|
| Straight edges at tile borders | Big images are cut into 640 px squares and each is searched alone, so a coloured area can stop in a straight line. |
| Buildings merge into blocks | One "building" polygon can cover a whole neighbourhood, streets included. Do not use it to count buildings. |
| Accuracy not measured | The percentages are shares of the image, not how correct the map is. Check maps by eye. |
| No real-world areas yet | None of the example results has map coordinates, so their areas are in pixels. |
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

1. Obtain both missing JFIFs and follow the [pending validation checklist](phase2/tile-edges.md#pending-validation).
2. Review seams and merged buildings against the originals and collect Atharv's per-class measurements.
3. Keep neighbouring-tile reconciliation separate for Stage 6E.
