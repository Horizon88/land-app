# Gallatin rank 96 · road reach and avalanche evidence

[Phone page](index.html) · [Earlier dossier](../mt96/index.html)

The original 241.3802490234375 m return fails endpoint reach. The new 157.9189453125 m line clears mapped proximity and remains a steep terrain review. Its closest mapped road lies outside the holding. No qualifying stop has a private route within the limit. Avalanche review, access rights, title, winter maintenance, sale and indirect control remain unresolved. No lead or score change.

## Audit method

1. Rebuild the Montana DNRC neighbourhood from the ski lot. Compare complete entity and mailing tuples only in memory, rerun the operating comparisons and refresh the tax-exempt reference, survey and subdivision signals. The corporate affiliation lookup is a manual check. No registry request. Reuse the published connected sets only after verifying unchanged geometry and all 44 directed observations. Apply the shared #668 permitted_footprint function separately to each parcel on each source, via the existing layer reader. All lots survive unchanged. The six-lot envelope is only a raster cache.
2. Read the same USGS products once. Use the native 1 m identity audit and the aligned bilinear 3 m grid used by #683. For windows which previously stopped early, reproduce the exact contributing windows and exterior nodata. Compare every previously measured hash, including the original 5e703f4c87b2e4b65c7204dcb8088dbcad62a0ccafa683c8efc5a86fa20f527b. Refit each layout independently. The floor applies to upper terrain. All 23 qualifying stops have a start above the floor.
3. Generate every contained downhill D8 arc on 15–25° cells with 15–25° grade. At each possible stop, including transit cells, propagate the highest reachable start in descending elevation order. Any lower start has the same endpoint and road distance with less vertical. This evaluates all paths for feasibility without listing duplicate paths. Counts are distinct endpoints within one layout, not independent ski runs. Road distances use projected cell centres and 2025 TIGER S1100, S1200 and S1400 linework. The prior WGS84 round trip differs at nanometre scale.
4. All 18 qualifying sets share the same winning loop. Recheck containment, sustained cells, peak connectivity and reachable acres for each. The 23 stops and 16 near misses on 09 are indexed separately. The new route returns directly from the top of the shorter cat ascent. Capacity uses the established four-person model over reachable terrain. Its vertical input is above-floor relief, not lap length.
5. Intersect mapped roads with each holding. Minimum straight-line distance to those intersections bounds every private-only route from below. A null bound means no mapped road in the layout. On 04 + 09, search instead for a grade-limited track to an eligible cell within a half-diagonal of the road, excluding the union of all three mapped conservation layers. Keep the remaining vector gap separate from verified terrain. The old 1.51946 m gap refers to the designated contact. The 0.76501 m segment reaches another point on the road inside the same lot and still crosses the easement. Southern winter evidence begins at the mapped road, beyond the off-property gap. Network paths are evidence of mapping only.
6. Reproduce the #453 source selection. Each cell row gives zero-based x and y from the upper left of the original native grid, slope, downhill aspect clockwise from grid north, canopy percentage and D8 path as flat row-major indices. For each target record the first entry within 50 m, zero-based segment, distance along the line and signed elevation difference to the target. Segment counts include positive differences only. A path stops once all targets are reached or flow ends. An entry inside the buffer need not touch the route itself. Canopy uses the verified 2024 USFS NLCD product and nearest-neighbour sampling. Advisory areas and public observations do not establish a hazard footprint. The cell files and local map support review only.

## Replay

Use the SnowRecon environment with its shared caches. Run from the repository root in this order. Live source changes may invalidate the frozen comparisons. Publication strips query strings and cleans only this lane's scratch. The initial run reserved an additional 49,152 bytes for a redundant TNM catalogue lookup before the job label was aligned.

```sh
python scripts/snowrecon_reach109.py inventory acquire
python scripts/snowrecon_sweep109.py
python scripts/snowrecon_land109.py screen refresh
python scripts/snowrecon_loop109.py
python scripts/snowrecon_land109.py southern
python scripts/snowrecon_private109.py
python scripts/snowrecon_canopy109.py
python scripts/snowrecon_flow109.py
python scripts/snowrecon_publish109.py build clean
python -m pytest -q tests/test_reach109.py
NODE_PATH=.west/node_modules node tests/reach109_browser.cjs
```
