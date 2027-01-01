# Park County and the missing Montana corners

[Phone view](index.html) · [Park dossier](../discretion-mt/park-49052034401010000.md) · [Earlier sample](../corners97/index.html)

## Park County

**Discretion review, 2.1502685546875 m under 150 m.** No eligible start reached 150 m. The pair remains the smallest layout combining the longer return, upper terrain and road reach. The steep warning remains because some slopes exceed 35°. The cat route and mapped return both avoid sustained steep terrain. Title and indirect control remain open. No claim or promotion.

The [sweep](park.json) checks the same four USGS native windows, mosaic digest and individual footprint fits as [#642](../site93/park.json). The #604 traversal uses the standard aligned 3 m surface derived from that 1 m mosaic. Both end cells and the edge grade must lie in the 15–25° band. Edges must stay within the clipped layout. Each start has at least one downhill edge. Sorting by elevation lets each cell inherit the lowest reachable endpoint of its downhill neighbours. This evaluates every start without cutting off returns below the floor. The endpoint digest uses little-endian int64 index pairs ordered by flat start index, local to the recorded analysis crop. Counts across layouts include shared cells multiple times.

## Montana

[Highest cells](peaks.json) covers exactly the 168 gaps in [#656](../corners97/peaks.json). Six additional 1/3 arc-second USGS tiles supplied byte ranges. Shared products were read in place. Distance to national forest uses the highest cell footprint, with centre distance recorded separately. Of 105 within 5 m, 72 had fewer than five stations. The 33 remaining corners yielded 29 groups. Group area includes connected recorded holdings from this sample only. Rank uses area times the greatest corner height above the local provisional floor. For five stations a positive regression gives a diagnostic height only.

For the ten selected groups the neighbour ledger records every comparison through the three-lot search depth. Matching uses recorded entities in memory. A point or gap cannot join lots. Every lot gets separate PAD-US, SMA and state checks. All overlaps are cut away, even when both dimensions are within 5 m. Five layouts broke apart. Five are excluded by the [earlier full entity and mailing match](../site91/field.json) and sort last. Two of those also include a lot inside a mapped operating area. The narrower fresh comparison cannot overturn the previous match. Unmatched control records cannot clear indirect ownership. Improved property and assessed values of at least $1 million total or $500,000 in buildings are flagged.

The [layout ledger](layouts.json) retains earlier regional traces separately from the fresh private search under `screen`. Fresh S2-P runs on the private polygon in EPSG:5070 with a 1 km terrain halo. The 500 m uphill search uses the unmasked DEM. The [calibration](../gate74/calibration.json) sets the minimum drop by the p90 ratio and ranks by the median. S3 requires 50 m of consecutive upper rise and 150 m above the layout’s own floor. Missing or marginal fits stay out. The mapped road limit is 1,000 m. The native queue takes one qualifying layout per block first, then descending calibrated drop up to eight. The ninth remains listed.

All eight selected Carbon County layouts remain pending. The indexed Phase 5 USGS DEM supplied zero valid native cells at those locations. No S4–S6 terrain verdict can be computed. [Earlier coverage checks](../site91/gaps.json) found no two independent controls for state data or Phase 6 point clouds. The best 10 m drop was 418.36767578125 m. Any layout with 10027216203010901 also carries built and high-value flags.

Sweet Grass West, North and Base are [cited together](../corners97/layouts.json). Their 482.558837890625 m return, steep review and [title and winter hold](../sweetgrass-result/index.html) are unchanged. No new terrain measurement was made there.

## Reproduction

From the repository root with the existing Montana caches and environment, run these stages in order in a clean output directory. Request logs accumulate within each stage. The final cleanup removes only this run’s Montana scratch.

```sh
.venv/bin/python scripts/snowrecon_sweep100.py prepare sweep
.venv/bin/python scripts/snowrecon_fill100.py fill rank checks
.venv/bin/python scripts/snowrecon_paths100.py terrain measure
.venv/bin/python scripts/snowrecon_publish100.py
.venv/bin/python -c 'import sys; sys.path.insert(0,"scripts"); import snowrecon_sweep100 as s; s.setup("mt"); s.clean("mt")'
.venv/bin/python -m pytest -q tests/test_sweep100.py
NODE_PATH=.west/node_modules node tests/sweep100_browser.cjs
```

[Park requests](park-requests.json) · [Park disk](park-disk.json) · [Montana requests](mt-requests.json) · [Montana disk](mt-disk.json)
