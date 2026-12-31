# Eastern Oregon snow-floor search

**Historical screen.** [SEARCH-GATE-2](../snowrecon_us_gate74_cascades/README.md) supersedes the regional verdict. The old mask missed Sweet Grass. Coverage remains partial.

[Open the grid inspector](../../docs/snowrecon_us/eor-mask/index.html). Checked 2026-12-31. No layout advanced to lidar in the earlier screen. The highest usable vertical on a new individual lot was 68.33710715756706 m on Baker 10S35VE00300. That is 81.66289284243294 m below 150 m. These are 10 m screening results only. No passes, lead cards, claims, scores or tiers were added.

## Mask before parcels

The mask was pushed first at 2aff118f75f61babecfcf3246e4feadbc219359a. It was rebased after #541 merged. [Nodes](nodes.csv) are on a 2 km lattice in UTM 11N, EPSG:32611, inside 2025 TIGER/Line county boundaries. [Stations](stations.json) links each node's list to GHCN USS records. The shared R0 fit uses SNOTEL records within 60 km, at least six qualifying stations, positive slope and r² ≥ 0.4. Blanks mean undefined r² or no qualifying floor. No new NRCS or AWDB requests.

The [mask](mask.geojson) is the union of 2 km squares centred on qualifying nodes, clipped to the six counties. County totals below count node centres. Harney had no qualifying node and no parcel queries. The grid cannot establish a parcel's snow floor. Each layout was refit at its own footprint centroid.

|County|Nodes|Qualified|County records|Prior citations|10 m samples|
|---|---:|---:|---:|---:|---:|
|Wallowa|2041|81|34|0|6|
|Baker|1999|586|1062|393|179|
|Union|1307|998|918|335|84|
|Grant|2929|503|435|358|23|
|Umatilla|2095|883|612|405|71|
|Harney|6624|0|0|0|0|
|Total|16995|3051|3061|1491|363|

## Parcel inventory and triage

A public ArcGIS catalog search did not locate a usable statewide ORMAP taxlot layer. The five [county services](sources.json) supplied geometry and taxlot identifiers. County and identifier together define a lot. A repeated ID inside one county is ambiguous. No owner records were retained.

The search used the USFS and BLM fee boundary in PAD-US 4.0 inside the mask. County spatial requests used a 40 m envelope around the line simplified by 30 m. Union required polygons of intersecting mask cells. The [inventory](candidates.json) retains spatial query spillover with reasons. Only full footprints inside the mask and within 5 m of federal land reached terrain checks. Unverified ownership remains unknown. The absence of a mapped public overlap does not establish private title.

The deduplication check included the EOR and PNW decks, assembly decks, earlier rank ledgers through #541, [Oregon forest edge](../../docs/snowrecon_us/fs-edge/or.ledger.json.gz), [owner blocks](../../docs/snowrecon_us/owner-blocks/west/or/ledger.json.gz) and existing lidar claims. Of 3061 records, 1491 were cited without rescoring. Other outcomes were 433 off edge, 290 over the 5 m public-land limit, 251 crossing the mask edge, 188 ambiguous, 19 effectively public, ten without a centroid floor, ten road or water records, six without a 10 m cell centre and 363 below vertical. Each partial overlap has area and depth recorded. Accepted strips were removed.

USGS 3DEP 1/3 arc-second windows were resampled to 10 m. Usable vertical is the high point minus the higher of the low point and snow floor, bounded below by zero. No intact lot reached even 145 m. No 15–25° descent could recover that missing vertical.

## High corners and adjoining land

Five lots had peaks at least 145 m above their floors. The [neighbour ledger](blocks.json) records 25 lots including the five seeds, 12 additions, four mask edges, three road or water records and one prior citation. The Grant and Baker identifier 10S35E00100 occurs on both sides of the county boundary. The Grant entry has a county prefix in the comparison table. The lot field retains the source ID.

Baker supplied no owner field. The Grant seed had no usable comparison name. The 412 one-to-five-lot comparisons therefore test contiguity only. All have separate fits and Getting-there distances. The BLM Surface Management Agency layer found 3117.2732737452793 m² on 10S35E09DD02402 at 36.731961292613676 m depth, excluding 159 comparisons. Another 86 separated after clipping. Their optimistic vertical is retained. Of the remaining 167, the best was 10S35E09DD02400 + 10S35E09DD02403 + 10S35E09DD02405 at 34.54523344873519 m. None justified a 1 m or DOGAMI request. No substitute elevation or lidar pass was used.

OpenSkiMap marks Anthony Lakes and Ferguson Ridge operating and Spout Springs abandoned. The nearest operating footprint was 20059.837975045633 m from a comparison lot. The Oregon IRS extract supplied 629 club records, but the five parcel comparisons lack complete tuples. Grant had no explicit resort zoning label. Baker zoning and development affiliation remain unknown. The map cannot clear ownership. No Rule 7 handoff arose.

## Verification

The acquisition ledger records 194353952 response bytes including failed queries and retries. The minimum recorded free space was 35796606976 bytes. Shared tiles remained in place.

From the repository root, use the SnowRecon GIS and Playwright environments. The tests replay the full grid from local station and TIGER caches, check parcel and layout fits and exercise the map at 390 and 1280 px.

```sh
python -m pytest -q tests/test_eor_mask.py
node tests/eor_mask_browser.cjs
```

To refresh, run scripts/snowrecon_eor_mask.py first. Publish and inspect the mask before using scripts/snowrecon_eor_edges.py with --acquire and a fresh EOR_WORK directory. Without that flag the publisher reads staged responses. Live parcel and DEM services can change.
