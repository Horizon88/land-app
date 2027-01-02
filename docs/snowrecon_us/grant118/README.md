# Grant County forest corners

[Phone report](index.html) · [Layout ledger](layouts.json) · [Native results](measured.json)

The 91 components are pinned to the anonymous graph in [#737](../front117/east.json). Only a matching-edge observation can seed a layout. Neighbours share the same verified component. Checking all original polygon boundaries inside those components added 14 connected triples to the initial 389 layouts and left the same top ten. No ownership or mailing fields were requested during geometry recovery.

The [initial desk](desk.json) records missing parcel polygons before the metered backup. The [recovered geometry](recovered.json) and [permitted geometry](land.json) use EPSG:5070 WKB hex. Both retain anonymous keys only. The boundary test uses each original lot against each cached fee, trust and SMA layer. Keep overlaps when width and depth are both at most 5 m. Trim larger overlaps. G2017 has no remainder. Its original outline is shown for context.

All fits use the retained layout centroid and cached GHCN inventory. Raster coverage is independent of the mask. The 10 m screen uses cached USGS 1/3 arc-second DEMs, a 15–25° directed descent and [the pinned ratios](../gate74/calibration.json). The best contained path carries forward for ranking. The first six qualified footprints with estimated high ground above the floor all share one source tile. The other four catalog checks have high ground below the floor on the coarse grid. These estimates cannot establish a terrain result.

TNM did not give valid counts. We read the required TIFF blocks in bounded byte ranges and counted valid native 1 m cells inside each retained layout. A missing block outside an irregular polygon caused an initial read error on the seventh layout. The completed counts use full bounding windows. The six measurements share the largest native window and its original NAD83 UTM 11 grid. That fixes the analysis lattice across subsets. Each window was checked against the source before bilinear 3 m analysis and the #689 endpoint sweep. The road distances use 2025 TIGER classes S1100, S1200 and S1400. The seven travel fields are distances in km to an airstrip, public airport, airline airport, major airport, town and cities of 50,000 and 100,000.

The 97.2109375 m minimum return deficit precludes discretion, block expansion and a new site package. No plot was reported to or picked by Edmund in this run. OpenSkiMap is a preliminary trigger only. The seven prior exclusions are last in [the noncandidate ledger](excluded.json).

## Replay

From the repository root with the project Python environment, use the retained data for offline checks. Regenerate only the report with `python scripts/snowrecon_publish_grant118.py`. Run `pytest tests/test_grant118.py` and `node tests/grant118_browser.cjs` with Playwright installed. The screen can be replayed offline with `python scripts/snowrecon_screen118.py run` where the shared elevation and station caches exist.

The acquisition order was grant118 desk, optional recover, screen118 land and run, grant_native118 catalog and native, grant_stops118, then grant118 close. The disk log records the original run. Do not replay network steps for ordinary report or test work.
