# Gallatin rank 96

[Phone dossier](index.html) · Steep terrain review. No promotion.

The reference is the original 03 + 04 + 09 footprint in #676. Its terrain gates, seven-station fit, travel and earlier listing checks are preserved in dossier.json. The lower 04 and upper 09 are the smallest combination giving the same loop with road contact. The access line is a proposal with an unbridged gap. The map and site findings apply to the original trio. The alternative layouts are comparisons, with their own measurements and travel in the two options files.

## Evidence and limits

- Montana cadastral comparisons used the recorded entity and mailing fields in memory only. The prior five-lot comparison includes operating boundaries and subdivision checks. The sixth lot matches the complete record of 09 and was checked separately for location, improvements, value and subdivision. No negative match can clear indirect control. The recorded class remains unknown.
- neighbours.json preserves the original search from 03. upper-neighbours.json expands from 09 and resolves the two earlier references beyond three-lot reach. These are directed observations. Each undirected connection appears twice. The two boundary files report depth and width per source and lot. All six geometries were kept intact.
- The original and additional options ledgers partition the connected sets by whether they include 08. The calibrated coarse screen and own-footprint fit precede native measurement. Combinations over three lots are listed for completeness and were not ranked. The original trio uses the replay verified against #676.
- The USGS catalogue timed out on alternatives. Existing product lists and an expanded query supplied the windows. Individual raster reads can fail or contain voids. The final mosaic must have complete coverage and every contributing native window must pass pixel comparison. Geometry and model grades are different from terrain slope. A minimum-distance search on the standard grid excludes sustained steep cells, limits absolute grade to 25° and penalizes climbing on the ski connector. The private approach ends at the closest eligible cell to the TIGER contact. No off-grid connection is assumed.
- Map coordinates are metres east and south of the upper left of the native window. Hillshade is smoothed and reduced for display. Exposure is computed before enlargement. D8 tests only the footprint and cannot predict avalanche runout, off-site sources or field conditions.
- County maintenance, state access and Montana DOT winter service are compared in 12 m buffers. Lengths from separate layers or agencies can overlap. County web pages returned 404 and catalogue searches did not establish winter service. Easement intersections use equal-area parcel overlays and projected route lengths. The three sources overlap and should not be added. BLM status, acquisition, exchange and right-of-way layers cannot establish title.
- Daily snow depth and water equivalent use NOAA GHCN records for SNOTEL stations with the existing winter coverage rules. All capacities assume no storm replenishment. Listing samples are incomplete. Service endpoints, response status, query digests and disk guards are in requests.json.

## Reproduction

Use the existing SnowRecon environment and shared Montana land, elevation, climate, road and travel caches. Run from the repository root with the virtual environment active. These commands access public services. Current records may differ. The final command consolidates request logs and removes only the local mt96 scratch directory.

```sh
python scripts/snowrecon_mt96.py control geometry replay
python scripts/snowrecon_mt96_access.py road land
python scripts/snowrecon_mt96_paths.py
python scripts/snowrecon_mt96_map.py
python scripts/snowrecon_mt96_choices.py snow alternatives measure
python scripts/snowrecon_mt96_retry.py
python scripts/snowrecon_mt96_extension.py inventory layers screen
python scripts/snowrecon_mt96_release.py
```

Offline verification uses `python -m pytest -q tests/test_mt96.py` and `NODE_PATH=.west/node_modules node tests/mt96_browser.cjs`. The browser test serves local files through Playwright interception.
