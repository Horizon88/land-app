# Utah block follow-up

This is a supplement to the [original comparison](../snowrecon_us_blocks_ut_nv_id/README.md). It changes comparison text inside existing cards. Published tiers, IDs, pins, votes, claims, resorts, gates, floors, travel inventories and the Sweet Grass benchmark stay unchanged.

## Reconciliation

The 574 pending footprint/floor combinations included 30 in Nevada outside this lane. Utah accounted for 544 distinct combinations, appearing 547 times across parents. We measured 441, excluded three disconnected unions and left 100 pending. The remaining total is 130. The site ledger retains parent memberships. Deduplicate on sorted lots **and** exact R0 floor for totals.

| Parent | Pending before | Pending after | Outcome |
|---|---:|---:|---|
| Summit PP-59 / PP-67-A-X | 20 | 17 | Point contact only. No combined route |
| Morgan 0958 / 5430 | 27 | 27 | Western seam reached the byte limit |
| Weber 230640002 / 230790001 | 138 | 0 | No better eligible layout |
| Monte Cristo | 75 | 0 | Single lot 12-04-000-0001 |
| Morgan 2176 / 2325 | 21 | 0 | No better eligible layout |
| Summit PP-61 / PP-65-A | 37 | 37 | Incomplete coverage |
| Cache 17-006-0005 | 22 | 0 | No better eligible layout |
| Cache 17-009-0001 / 0002 | 14 | 0 | Single lot 17-009-0002 |
| Morgan 1238 | 11 | 0 | No better eligible layout |
| Cache 17-009-0003 / 17-010-0006 | 20 | 9 | Existing simplification retained |
| Weber 230070021 / 230070023 | 43 | 10 | Existing simplification retained |
| Weber 230070012 / 230070039 | 119 | 0 | Existing simplification retained |

[Layouts](layouts.json) retains the exact measurements, gate results, reasons and counts of missing 3 m analysis cells within the footprint and 5 m halo. Missing means absent from the accepted mosaics. It does not prove absence of lidar. [Sites](sites.json) gives parent comparisons. [Handoff](handoff.json) includes the six previous options and two additional ones, with distances. Terrain approval does not clear a transaction or establish a lead. Ownership type, title restrictions, easements, winter access, sale and resort checks remain unknown for alternatives.

## Route and source evidence

[Routes](routes.json) records separate cat and return checks. Morgan 0958 and 2053 replayed the original measurements exactly. Their cat lines touched 9 and 23 isolated cells above 35° respectively, with zero sustained hits. Both returns had zero steep hits. Summit's lots meet at one point with a gap of 0 m and a shared edge of 0 m. The separate routes on each lot do not connect the pair. Steep area higher than the return is a terrain indicator only. It does not model avalanche paths.

The existing [adjoining-lot ledger](../snowrecon_us_blocks_ut_nv_id/adjacency.json) and public strip measurements supply the comparison graph. UGRC footprints were read by parcel ID only. Three repeated Weber IDs were disambiguated by the original adjoining area. Multi-lot comparisons have no verified common ownership. No positive gap is bridged. Links require a shared edge or an overlap penetrating at most 5 m. The original ranking and gates apply.

All four TNM retries returned 200 on the first attempt. [Source evidence](sources.json) includes the URLs, tiles, response statuses, meter and free disk. The UGRC Flaming Gorge 1 m tiles passed the two #429 controls. The Summit and Morgan index returned Northern Central 0.5 m tiles instead. A separate [equivalence check](calibration.json) rejected these after a 2.8795166015625 m return difference. No layout is measured with that source. The fallback used the 1 m USGS COGs, omitting non-COG products. It resolved Morgan 1238. The wider Summit reads did not cover their required masks. The 2 GiB meter stopped the last Morgan seam request after 2,147,460,269 reserved bytes across the run.

## Replay

From #430 with #429's pinned commit available, run scripts/snowrecon_ut_blocks_finish.py in stages. Use prepare, routes, acquire, calibrate, ugrc, wide, seam, compute and publish. The live run interleaved requests under one locked reservation counter and repeated compute after the last window. Different host availability or download order can change which windows fit. Scratch rasters are local only. Offline checks use tests/test_ut_blocks_finish.py, tests/test_blocks_ut_nv_id.py, tests/test_neighbour_evidence.py and tests/blocks_ut_nv_id_browser.cjs.
