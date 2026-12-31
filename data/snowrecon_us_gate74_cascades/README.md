# Eastern Oregon and the Cascades · SEARCH-GATE-2

[Phone inspector](../../docs/snowrecon_us/gate74-cascades/index.html) · [Coverage](coverage.json) · [Open windows](gaps.json) · [Handoff](handoff.json)

**Partial coverage.** This replaces the regional interpretations of [#550](../snowrecon_us_eor_mask/README.md), [#556](../snowrecon_us_cascades/README.md) and [#560](../snowrecon_us_return_cascades/README.md). Their recorded site measurements remain available. Missing terrain, lower-ranked routes and unreviewed land stay open.

## Results

Of 2,559 scheduled windows, 1,399 had terrain in the core. The gap ledger records the 1,160 without core data plus 375 read windows with missing source tiles in the padded extent. The 21 available 3DEP tiles produced 1,213,824,140 directed starts including aprons, 58,873,965 calibrated survivors and 36,248,723 potential upper rises. **81,904 unique terminals** met the full upper screen. Of those, 73,670 were in the Cascades and 8,234 in eastern Oregon. **26,248 ended below the provisional floor**, including 3,519 in eastern Oregon. The archive cites 29 previously measured footprints by route.

Of the 40 highest uncited paths, 35 lie wholly on public land on both federal maps. Three bases warranted parcel review. No new layout qualified for lidar. No pass or lead was added. The other two routes remain open for map or title review.

| Rank | Finding |
| --- | --- |
| 1 | [Chelan](chelan.json) 271613410020 has PAD-US depth 8.984883870458859 m and SMA depth 9.120134958645412 m. Its seven-station fit has r² 0.3965886748610726. |
| 4 | In Snohomish, PAD-US covers the line but SMA leaves 131.51924381914375 m uncovered. The only parcel intersection covers 5.419005656043872% and misses the base. |
| 7 | The whole Yakima line falls inside TIGER/Line 2025 AIANNH area 4690R. BLM identifies BIA and USFS. Private title is unverified. |
| 16 | [Baker](baker.json) 08S38E02900 has PAD-US depth 37.46136251833734 m and SMA depth 37.46147437922811 m. Both neighbours also exceed 5 m. |
| 30 | [Chelan](chelan.json) 241603110300 has 13 stations and r² 0.24713996779650166. Recorded improvement value is $49,868. |

The three parcel checks include every touching neighbour and the lots carrying at least half a descent. Each lot retains both overlap measurements and Getting-there distances. A strip passes only if both width and depth are at most 5 m on each source. For example, 241603110200 has PAD-US depth 2.156416605548525 m but SMA depth 12.361373910633247 m. No smaller qualifying layout was discarded. Common ownership is unknown. The Chelan county service timed out on its recorded retry, so no common ownership was inferred. All six lots examined around rank 1 are included alongside the earlier 25 [floor near misses](near.json), even when boundary review also applies.

Four SMA requests returned HTTP 500. The fallback intersected the actual public polygons identified by the agency index, excluding private and undetermined classes. The initial errors remain on the cards. OpenSkiMap put 27 lines within 20 km of operating terrain and 13 outside. None is cleared for ownership or subdivision. Owner class, deed restrictions, easements, winter access and sale status remain unknown for these new bases.

## Checks before the regional search

[Calibration and native replay](controls.json) used [the pinned gate](https://github.com/Horizon88/land-app/commit/4b4a85e5bd7bef01148417313d1a97dce9e0ba1e). The expanded hint included Sweet Grass. A 470.4073501808093 m connected descent crossed Base and North, finished below the floor and had 50.32964571548064 m of qualifying upper terrain. The benchmark footprint reproduced 2236.420707153126 m with six GHCN SNOTEL stations. The same-owner search recovered Base + East and the three lots 40111708101010000, 40111705101010000 and 40111707101010000 together.

The original USGS 1 m products reproduced 482.558837890625 m return and 804.4054647218741 m above the floor. Both cat and return routes recorded zero sustained steep-cell hits. The trio surfaces for steep terrain review. The three Yellowstone Club lots are excluded and sort last.

[Earlier site checks](previous.json) retain all 401 connected combinations of the 11 matching Deschutes lots, including 26 [existing two-control DOGAMI measurements](../snowrecon_us_or3_pair/README.md). The high-corner pair retains 261.4051513671875 m of return. This is a comparison of existing evidence. The 375 remaining combinations have their original reasons. Ranks 384 and 459 remain excluded for operating terrain on their lots.

[Washington replay](replay.json) used the cached, verified USGS grids and the 15 exact [prior footprints](../snowrecon_us_return_cascades/measured556.json). Each own-footprint fit and measured return agreed with [#556](../snowrecon_us_cascades/lidar.json). All were below 150 m, with a maximum of 89.9600830078125 m. These are geometric comparisons, with no assumed common ownership. The WA DNR HTTP 403 remains recorded. No alternate access was attempted.

[The 25 historical floor near misses](historical-near.json) come from 337 earlier site and layout fits. Grant 273 and 296 each have n = 5 and r² = 0.29922191211817245. Exact station sets are attached. No near miss qualifies at R0. No alternate snow model was used.

## Regional method

1. The [search hints](hint.json) use the original 2 km grids for six eastern Oregon and 23 Cascades counties. The shared gate includes qualifying nodes, buffered five-station and near-threshold nodes, and 62 km station circles. Schedule the union of the county areas and the hints with their 1 km halos. County assignment uses the terminal point. Paths can cross masks and county boundaries.
2. The [companion scanner](https://github.com/Horizon88/land-app/commit/0661c359d2eba1c433f9b08accd72b1be623e0b6) reads USGS 3DEP 1/3″ terrain on 10 m cells in EPSG:5070. Each 12 km core uses a 3 km apron. The three padded origin counts include overlapping aprons and count directed 15–25° starts, calibrated survivors, then potential upper rises. The scanner keeps the strongest qualifying path per core terminal. Only the final corridor counts are deduplicated.
3. The ten matched sites give median 0.7617123451188657 and p90 0.9306833983331612. The keep test is drop × p90 ≥ 150 m. Rank by drop × median. Within 500 m upslope the high point must reach 150 m above the nearest qualifying node floor and include 50 m of 25–45° rise. The return bottom is unrestricted. Only a block’s own 60 km GHCN SNOTEL fit can qualify it for R0.
4. [All ranked paths](paths.jsonl.gz) retain the terminal ID, node, heights, rank, prior citations and ordered cell indices. For window x_y and index i the centre is (12000x − 3000 + 10(i mod 1800 + 0.5), 12000(y + 1) + 3000 − 10(⌊i/1800⌋ + 0.5)). [The first 40 uncited routes](../../docs/snowrecon_us/gate74-cascades/corridors.geojson) go to PAD-US fee, BLM SMA and parcel intersection. Parcel geometry alone cannot establish private ownership. A lot containing the base or covering at least half the line warrants review if private. Operating footprints, runs and lifts can trigger exclusion or review. Distance cannot clear affiliation, subdivision or ownership.

## Reproduction

Use the project GIS environment, the #556 native cache under CASCADES_WORK, the original shared DEM and boundary caches, and a fresh EOR74_WORK directory. The prepare step compiles the unchanged companion scanner from #567. The gate and scorer are unchanged.

```sh
python scripts/snowrecon_gate74_cascades.py prepare controls previous replay schedule tiles run
python scripts/snowrecon_gate74_cascades.py rank baker parcels chelan wa_evidence ski publish
python -m pytest -q tests/test_search_gate2.py tests/test_gate74_cascades.py tests/test_return_cascades.py
node tests/gate74_cascades_browser.cjs
```

[Parcel service receipts](land-sources.json) and the handoff account for the 2 GiB budget and 5 GiB free-space guard. This run used 1,941,736,026 bytes. The lowest recorded free space was 12,240,678,912 bytes. The schedule includes partial windows and windows without DEM data. No tier, claim or scoring changes.
