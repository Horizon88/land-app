# Winter approach evidence

[Site paths and request log](snowrecon_us_winter_access_3.json) · [Plot Swipe display data](../docs/snowrecon_us/winter-access-3.json)

Of 36 sites, 20 have a mapped connection to a published winter service segment. All 20 have an unverified approach. No site has end-to-end evidence of plowing or a confirmed seasonal closure. These observations do not change eligibility, scores or the live R0 rules.

| Sites | Partly plowed | Unknown | Evidence |
|---|---:|---:|---|
| Montana | 11 | 1 | MDT winter level of service. The disconnected site retains its reachable road stub. |
| Idaho | 0 | 9 | ITD winter reporting segments describe conditions. They do not establish service. |
| Washington | 4 | 0 | WSDOT and Chelan County. Both Chelan approaches reach the county layer first. |
| Wyoming | 0 | 6 | WYDOT returned zero routes in the six search windows. No county coverage was verified. |
| Anchorage | 5 | 0 | Four paths reach municipal service first, one reaches AKDOT&PF first. |

## Reading a path

Each site has a zero-based `selected` index into `paths`. The 43 paths include separate routes to overlapping agencies. Each segment's `source` resolves to a named record in the same site's `sources`, with URL, query, hit count and a digest for used winter geometry. A null segment source means unverified. Coordinates are longitude, latitude. Distances use local UTM metres.

The #249 method starts at the closest eligible TIGER 2025 road contact to the boundary and follows shared road vertices. The search uses a 30 km buffer envelope. Primary and secondary roads can match state service. Municipal and county matches also allow local roads. A match requires at least 60 m of agreement within 12 m. This is a map comparison, with possible errors on parallel or misaligned roads.

`nearest_published_plowed_m` includes the straight boundary gap and road distance to the start of the first matched edge. The gap is unverified and may be impassable. `length_m` excludes that gap and includes the first matched edge so the citation can be inspected. `local_m` is the S1400 portion. Unknown distances stay null even if the fallback reaches a highway. Published service does not establish today's road condition, permission or winter access rights.

## Coverage gaps

The per-site [ArcGIS search](https://www.arcgis.com/sharing/rest/search) entries record county searches including Converse and Natrona. A catalog hit alone gives no maintenance credit. The following endpoints were unavailable during the run.

- [Natrona area snow routes](https://maps.casperwy.gov/nrgisc/rest/services/Transportation/Snow_Routes/MapServer) and [Skagit](https://geo.skagitcountywa.gov/server/rest/services/PublicWorks/SnowPlowPriorityWebMap/MapServer)
- [Chelan road atlas](https://atlas.co.chelan.wa.us/arcgis/rest/services/PW/CCRoadStats/MapServer). The [published priority routes](https://www.arcgis.com/sharing/rest/content/items/c61a5252b1f842c989a3fb71a2473b5a/data?f=json) were reachable.
- [USFS MVUM](https://apps.fs.usda.gov/arcx/rest/services/EDW/EDW_MVUM_01/MapServer/1/query), [Overpass](https://overpass-api.de/api/interpreter) and [Kumi](https://overpass.kumi.systems/api/interpreter). Local Geofabrik extracts supported winter tag counts for 27 sites in Montana, Idaho and Wyoming. [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright). Supporting data cannot establish plowing.

## Replay

Use a fresh empty WINTER3_WORK directory. Run `python scripts/snowrecon_winter_access_3.py` with the shared TIGER county archive cached and the three pinned R2 commits available if their shards have not landed. The script uses local state PBF extracts when present. Review the generated source log and both output digests before updating privacy pins. Run `node tests/winter_access_3_browser.cjs` for landed cards. Set WINTER3_OVERLAY=1 to test all 36 using the pinned sibling decks without modifying the checkout.
