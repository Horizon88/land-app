# SEARCH-GATE-2 · shared calibration

The Sweet Grass return crosses North and Base. West enters via the adjoining same-owner group. The 1 km halo search retains a 470.4073501808093 m directed line ending at 2197.967595264326 m, below the 2236.420707153126 m site floor. Its uphill neighbourhood contains 50.32964571548064 m of consecutive steep rise. The full trio's greatest unrestricted pitch-band drop on 10 m is 523.6298773982471 m. This latter maximum supplies the ratio denominator before applying the uphill screen.

The matched controls use #549 layouts with a positive directed return and the benchmark. These include overlapping layouts, so the sample describes screening performance only. The linear 90th percentile needs no override. The shared gate requires 150 m on lidar as before.

The #404 USGS windows were fetched again. The replay matched the published return and supported vertical, cat and return polylines, days and steep run exactly. The steep review remains separate from any land clearance. Yellowstone Club resolves through the prior cadastral containment check and sorts last.

Import snowrecon_search_gate2 from scripts. Pass all finite terrain in the halo to paths, without any hint mask or snow cutoff. Use footprint only for matched controls. Run upper with the provisional floor, then site_fit on each clipped WGS84 layout. Use the #555 category string in land_status. A verified clearance requires independent checks. The final decision delegates to the unchanged shared evaluate function.

Local regression command is python -m pytest -q tests/test_search_gate2.py. Full replay uses python scripts/snowrecon_cal74.py replay ground terrain surface report with the existing project caches. Run each stage in a fresh Python process. The report includes disk samples, byte counts, fit stations, both ranking ratios, geometry and the ledger references.

## Montana and Wyoming reopening

The regional negatives in #549 and #554 are suspended. Their individual measurements still stand. The search schedules both states, including terrain outside the hint polygons. Only 20 elevation tiles were available within the combined transfer budget. Of 4,588 scheduled windows, 1,096 had samples. Coverage can be partial even within a window. The 94 absent tile identifiers are recorded under no_10m_window in results.json. Tile margins and lower ranks remain open.

The native traversal uses a 12 km core and a 3 km halo. It follows the lowest reachable elevation along directed 15–25° links. An uphill bound filters impossible starts before the exact 500 m uphill search. A provisional floor comes from the nearest qualifying grid fit. The best qualifying drop per terminal cell is retained. S2 counts refer to origins in padded windows and include duplicates. Counts after S3 use distinct endpoints inside state boundaries. A path is set aside only if a measured geometry covers the whole line. Adjacent paths can still describe one hillside.

The compressed archive in data/snowrecon_us_gate74/paths.jsonl.gz stores all 110,879 paths in rank order. An identifier has the form x_y.terminal. Each line index is row-major in a 1,800 by 1,800 grid. The EPSG 5070 cell centre is (12000x − 3000 + 10 column + 5, 12000(y + 1) + 3000 − 10 row − 5). The node tuple gives easting, northing, state and the fit index in the corresponding #549 grid. The phone GeoJSON removes collinear vertices.

The first 40 uncited paths all ended in Montana. Wyoming has 17,153 ranked paths and no top-40 parcel determination. The land step checked the base or at least half the length. Four private bases yielded one failed edge, one unqualified site fit and two anchors with qualified fits. The adjoining search tested the anchor and two further rings for one to three lots. The PAD-US and BLM surface management agency checks require USFS or BLM contact within 5 m on both layers. SMA gaps are local to the queried features. State, SMA and PAD-US overlap widths and depths are separate. The 5.290810134013141 m PAD-US gap exceeds tolerance even though the SMA gap is 0.9641223861581162 m. The earlier forest-edge inventory for 25010528201010000 and 25010533201010000 is in docs/snowrecon_us/fs-edge/mt.ledger.json.gz.

Three layouts used native USGS 1 m windows and the existing #549 measurement pipeline, including its 3 m route grid and native exposure check. All failed independent gates before Rule 10 clearance. No clearance is inferred. No claims, promotions or diligence handoffs. The 23 historical floor near misses are separate from new measurements.

## Regional replay

Use the original shared project caches, the 20 named tiles in coverage.json and a fresh .west/g74region directory. Compile with a compatible C++17 SDK.

```
mkdir -p .west/g74region
c++ -O3 -std=c++17 -shared -fPIC scripts/snowrecon_gate74.cpp -o .west/g74region/scan.so
python scripts/snowrecon_regate74.py schedule download suspended prior run
python scripts/snowrecon_regate74.py features intersect neighbours blocks
python scripts/snowrecon_regate74.py acquire measure publish
python -m pytest -q tests/test_search_gate2.py tests/test_regate74.py
NODE_PATH=.west/node_modules node tests/gate74_browser.cjs
```

The archive and phone report describe this run. Remote parcel features and tile availability can change. The regional publisher checks the observed Montana-only shortlist, cadastral classification and failed outcomes before publishing. A different shortlist needs fresh land and operating-area checks.
