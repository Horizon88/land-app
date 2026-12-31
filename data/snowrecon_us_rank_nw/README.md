# Northwest ranked layouts

None of the 11 layouts reaches the 150 m return gate. Snohomish is closest at 139.5 m, 10.5 m short. No discretion case or new lead. Existing ranks, tiers, claims and scoring inputs are unchanged.

[Ranking](ranking.json) replays the #461 US cross-list harness at b9b95575b187de49da99604a61e1e814f9c156b5. The first four rows are the assigned sites. The last three are reserves. The comparison selects the best road-reachable layout with a mapped cat route and descent to investigate, preserving a passing parent. A tie favours fewer parcels.

| Rank | Site | Contacts | Parent return m | Best comparison return m | Shortfall m | Block result |
|---|---|---:|---:|---:|---:|---|
| 10 | MT-O129 | 11 | 104.7388916015625 | 134.4012451171875 | 15.5987548828125 | Pending floor, add 56369136101020000 |
| 12 | PNW-53061-27082500100100 | 8 | 139.5 | 139.5 | 10.5 | Parent fails return, neighbour ownership pending |
| 15 | MT-O174 | 9 | 126.95062255859375 | 126.95062255859375 | 23.04937744140625 | No eligible neighbours |
| 16 | MT-O176 | 7 | 104.85443115234375 | 104.85443115234375 | 45.14556884765625 | No eligible neighbours, built-on flag |
| 17 | MT-O101 | 8 | 102.050537109375 | 102.050537109375 | 47.949462890625 | No eligible neighbours |
| 18 | MT-O50 | 8 | 83.8443603515625 | 94.85205078125 | 55.14794921875 | Pending floor, add 56395630101020000 |
| 20 | MT-O78 | 9 | 82.715087890625 | 82.715087890625 | 67.284912109375 | No eligible neighbours |

## Interpretation

The Montana sites have 2–5 qualifying stations within 60 km. R0 requires at least six. Their returns are terrain-only maxima. The descent calculation omits the snow-floor preference, so the absence of a floor cannot conceal a qualifying drop. Above-floor vertical and capacity remain unknown. Snohomish has nine stations, a floor of 971.1725145701055 m, 311.302216875207 m above floor and 3.121309115840676 days. Only its intermediate return gate fails.

[Site evidence](sites.json) includes prior gaps, contact lengths and overlap depths, forest-edge high cells within 5 m, road gaps, routes, steep shares and sustained runs, #453 exposure and seven travel distances. All terrain uses the public-land subtraction. The rank 17 and 20 matching neighbours share 603.4372672377976 m and 624.0884866753426 m respectively, but each whole-parcel union has two separate parts. No disconnected combination was scored. Corners remain in the ledger.

Snohomish County's tax parcel service reported no available servers. The statewide Current Parcels layer confirms the four previously recorded edge neighbours and adds corner contacts. The earlier six-lot grouping in the WA western block ledger establishes adjacency only. The prior single-lot attempt in data/snowrecon_us_or_blocks_lidar.json recorded incomplete coverage. No completed exact 1 m layout was repeated. The 2016 Western North tile covers all 2,570,283 required parent cells including the 5 m buffer. The King County tile adds none. No point cloud or coarser fallback was used.

The [handoff](handoff.json) lists additions for separate title, travel and resort checks. The parent land screen is carried through. No new resort clearance, winter road rights, easement coverage, assessed value or availability is inferred.

## Reproduction

Run `node tests/rank_nw_replay.cjs --check`, then `python scripts/snowrecon_rank_nw.py` with NW_WORK pointing at a fresh scratch directory and the existing snowline, access and TIGER caches. County service recovery requires a fresh ownership check. The live reader stops if its availability changes. Checks include `python -m pytest tests/test_rank_nw.py` and `node tests/rank_nw_browser.cjs`.

[Receipts](sources.json) cover 12 distinct tiles. Each site mosaic is a separate metered run. A shared tile is charged once to its first reader. The largest run used 940,701,155 bytes. All runs together used 2,950,516,240 bytes including service discovery. Full native files were read in byte ranges, with wide clipped windows for analysis. The non-COG Western North DEM passed lossless pixel, transform, CRS and nodata checks. Analysis uses 1 m coverage and exposure, and the shared 3 m bilinear terrain grid. No shared tiles were removed.
