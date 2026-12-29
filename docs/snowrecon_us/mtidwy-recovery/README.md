# Montana, Idaho and Wyoming recovery audit

The viewer uses `#snowrecon-mtidwy-recovery`. It shows 12 Idaho titles, all rejected. Six bind on intermediate return, four on vertical above the snow line, one on road distance and one on sustained steepness. No pass sites or discretionary inclusions were found.

## Scope and limits

The audit covers the records counted as ambiguous by the four upstream sweeps. Other upstream counters, such as fragmented or invalid keys in the Wyoming sweep, have separate meanings and are outside this count. The source pins are in [audit.json](audit.json).

| Sweep | Ambiguous records | Resolved | Unresolved |
| --- | ---: | ---: | ---: |
| Clearwater and Montana | 188 | 0 | 188 |
| Wyoming and southern Idaho | 4 | 0 | 4 |
| Idaho grid | 338 | 171 | 167 |
| Red Lodge, Adams and Elmore | 7 | 7 | 0 |

The Montana cases lack a confirmed private classification. Four Wyoming records have a county mismatch. Invalid source keys are identified by batch and zero-based feature offset. No substitute parcel number is assigned. The audit records duplicate occurrences separately from distinct titles. Resolved records include public exclusions and previously published land.

We compared the saved service counts with the returned features. Adams cells 155 and 156 had fewer distinct features than their original counts. Repeating both spatial queries and comparing the complete responses reproduced the cached sets exactly, including six redundant features in each response before deduplication.

[Coverage](coverage.json) measures the TIGER-clipped footprint in native cells. The original Idaho grid and Red Lodge writers reject every missing or nonfinite elevation before saving. Their audit uses those strict reads and checks the packed mask hashes. Adams and Elmore use county clips from that Idaho grid. Montana, Wyoming and southern Idaho use sequential 3DEP window reads with a mask digest comparison. For Wyoming and southern Idaho the published mask contains the reduced parcel query footprint. The replay also compares the full high-ground pixel count and checks every queried pixel against the new elevation mask. The original five Clearwater windows have a separate check in the audit.

## Terrain and evidence

Coalesce repeated geometry and union parts by source key within the county. Exclude conflicting counties, tribal intersections, non-private PAD-US fee land and uncertain classifications. Screen connected sections separately so disconnected sections cannot jointly provide a return or vertical. Of 26 sections, 25 had a DEM sample. The map shows the best-ranked section per title, including its own area and centroid. The shared gates evaluate the measured sections without changing thresholds. A single eligible miss of at most 5 m requires all other gates to pass.

The [Bitterroot evidence](../../bitterroot/evidence/base_usfs.json) repeats the original 3 km search on public terrain for the 12 corridors. Ward and Bear Creek cases appear first. Distances to wilderness and the original east-side reference measurements are preserved. Each fitted rung has its own vertical and path lengths. A null floor means no verified fit. Winter designation remains unknown. The source checks could not establish permission for any corridor.

## Rebuild

Use a checkout with the pinned commits and the original field-restricted sweep caches. The Bitterroot cache requires the Montana PAD-US archive and Selway boundary. Run `python scripts/snowrecon_mtidwy_recovery.py build --bitterroot-cache PATH`. The separate `check` command validates the published artifacts offline. The process reads source tiles sequentially, creates no scratch raster files and removes the temporary geometry and routing JSON files at the end of the build.
