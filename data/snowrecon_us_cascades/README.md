# Cascades return checks and Baker boundary review

**Historical screen.** [SEARCH-GATE-2](../snowrecon_us_gate74_cascades/README.md) supersedes the regional verdict. The old mask missed Sweet Grass. Coverage remains partial.

[Phone inspector](../../docs/snowrecon_us/cascades/index.html) · 31 December 2026

The strongest 10 m estimate in Whatcom was 227.08102314283065 m. The corresponding layout returned 68.308837890625 m on lidar. The longest measured return among all 15 was 89.9600830078125 m in Kittitas, 60.0399169921875 m below 150 m. Every layout missed the return gate independently of steepness.

## Baker first

[Recheck](recheck.json) links all 159 boundary holds in [#550](../snowrecon_us_eor_mask/blocks.json) to their alternatives. All include 10S35E09DD02402. Of 16 lots only that lot exceeds 5 m, at 36.731961292613676 m on BLM SMA. County taxlots establish geometry only. Independent county tenure is unknown. PAD-US and SMA were measured separately. Dropping the offending lot and subtracting public land on the trimmed alternative gave 221 distinct polygon comparisons including disconnected pieces. Empty removals are explicit. Trimming requires survey.

Every remainder received its own R0 fit and 3DEP check. Maximum vertical was 38.092934851609016 m and maximum connected return was 13.365641337565421 m. No connected line is recorded as null. None qualified for lidar or owner lookup. The other 167 vertical misses and 86 separations retain their earlier dispositions.

## Cascades

[Nodes](nodes.csv) and [stations](stations.json) cover 41,185 TIGER county grid centres in UTM 10N, spaced 2 km apart. [The mask](mask.geojson) joins the squares around 17,490 qualifying centres and clips them by county. GHCN USS SNOTEL within 60 km, at least six stations, positive slope, r² ≥ 0.4. Blank fits lack usable evidence. Each layout was refit at its centroid.

[Parcel ledger](parcels.json) covers a targeted sample across 23 counties. Along PAD-US USFS and BLM edges inside the mask, sample vertices at most 60 m apart. Query 2.2 km windows around high points reaching 140 m above the node floor and the five highest available per county in the cached pass. Add high points from sparse 3DEP fills. This can miss land between windows and lower approaches. Only in-mask terrain is evaluated. 817 windows yielded 2,535 keyed parcels. Another 279 feature occurrences lacked usable IDs and remain unresolved. Adjoining checks added eight IDs. Of 2,543 total, 1,632 cite prior work including WEC, SC, PNW, OW2, owner blocks, FS-edge and claims. 35 were outside, 304 farther than 5 m, 14 large lots over 90% public, 453 over the PAD depth limit and one without remaining private area.

[Return ledger](triage.json) records 104 candidates. BLM SMA full-lot depth exceeded 5 m on 36. Accepted strips are removed before terrain work. County geometry provides no separate title clearance. The 68 remaining singles and their touching pairs and triples give 241 comparisons. These are geometry groups with ownership unknown. A shared boundary does not establish common control. No additional ownership consolidation is inferred. The 10 m D8 proxy maximises downhill vertical with both endpoint slopes and edge grades in 15–25° and the entire line above the footprint floor. It is for ranking only. 193 had a line, 44 had none, three had incomplete USGS coverage near the Canadian border and one had no cell centre. Operating polygons and linked run/lift buffers triggered nine lot exclusions. All 25 affected comparisons sort last. OpenSkiMap cannot clear ownership or club status.

Of 28 remaining layouts reaching 150 m vertical and 140 m return, the first 15 by return went to [native lidar](lidar.json). The other 13 remain unmeasured under the cap. Six USGS products were identity checked, including lossless local conversion where needed. The grids take the first finite sample in catalog order. All required cells including the 5 m buffer were present. State lidar was unused. WA DNR returned 403 in #542. No bypass or LAZ substitution. Exact gates, road gaps, routes, sustained steepness, exposure above the return and capacity are retained. A mapped cat route and return avoiding sustained steep cells allow steep review. No measured miss is within 5 m.

Washington statewide geometry lacks owner and mailing fields. The 1,001 IRS records cannot establish a match without them. Improvement and high land value flags use the public building value and three times local median land value density. Title, easements, zoning, subdivision, affiliation, winter road status and sale status remain unknown. Distances are straight-line kilometres. No registry requests, purchases, new claims, scores or tier changes.

## Replay

Use the existing GIS environment and shared NOAA, TIGER, PAD-US, OpenSkiMap, access and 3DEP caches. Set PYTHONPATH to scripts and CASCADES_WORK to a fresh private scratch directory. In snowrecon_cascades run recheck_inputs, recheck, grid, points, points(True), acquire, screen for OR and WA, neighbors, outside, screen for WA again, source_groups, triage, neighbors and operating. Review ranking before catalog, flags, download and measure for each selected prefix, then publish. Live service results can change. [Request log](sources.json) includes failed and preliminary requests, including HTTP 500 on broad SMA queries resolved by individual feature IDs, an unused partial x63 tile and a TNM point-cloud timeout. Shared tiles were preserved.
