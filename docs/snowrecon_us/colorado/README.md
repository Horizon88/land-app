# Colorado Rockies and central Montana

[Colorado review](index.html) · [Montana candidates](index.html?region=mt) · [Sweet Grass County plot](index.html?region=mt#MT-510D28D0A6A517B8?layers=slope)

## Screen results

| Region | Windows | Qualified snow fits | Cadastral records | Singles and assemblies | Routed | Pass | Discretion | Near | Unverified |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Colorado | 45 | 39 | 22,968 | 14,469 | 774 | 0 | 0 | 0 | 0 |
| Montana | 17 | 7 | 1,428 | 855 | 66 | 1 | 0 | 0 | 5 |

These are sums across search windows. Parcels can occur in multiple alternatives. The mining district names identify search areas and do not establish claim status, title or availability. The review view shows the highest scoring rejected example in each window that produced a failure. These examples have red fail badges and remain outside the candidate list. Colorado opens in review because it had no qualifying plots.

In Colorado the first recorded blocker was supported vertical for 345 alternatives, intermediate return for 327, capacity for 54, sustained steepness for 42 and cat transport for six. A site can fail several checks. The five unverified Montana alternatives share land and lack a qualified snow fit.

## Evidence and limits

- [Colorado report](report.json) and [Montana report](montana-report.json) contain the fit, station histories, queried bounds and reconciled record counts by window, plus terrain grid and Census input hashes. [Colorado plots](index.json) and [Montana plots](montana-index.json) separate candidates from rejected examples.
- Start with the shared 60 km SNOTEL regression at each window center. Keep missing fits unverified. No substitute elevation is used. The storm interval comes from the nearest station in that fit inventory with eligible depth observations.
- Use USGS 3DEP one-third arc-second data reprojected to 10 m grids in UTM 13N for Colorado and 12N for Montana. Screen connected terrain with 145 m relief, including one standard error below the fitted line for connectivity. The gate measures vertical and skiable acreage above the actual snow line. The purple map uses Terrarium tiles for visual context.
- Query county ArcGIS polygons in Colorado using only feature and parcel keys. Montana uses DNRC vacant and improved parcels, with identifiers, county code, tax class and land areas. Reject ambiguous IDs, invalid geometry, edge-truncated terrain, public overlap and intersections with 2025 Census AIANNH. Exclude every PAD-US fee class except PVT with the southwest Montana boundary tolerance of 0.005% per parcel bounded at 1–5 m². Private status is inferred. The Sweet Grass plot touches USFS land and has about 0.096 m² of mapped fee overlap within that tolerance.
- Check individual parcels, pairs sharing 20 m of boundary and larger assemblies merged by longest shared edge. The 200 ha cap applies to assemblies. Road distance is to 2025 TIGER primary, secondary or local roads. Neither proximity nor public adjacency grants winter access.
- Run the Western route model and shared US gates. Full qualification requires both 150 m of snow-supported vertical and a 150 m intermediate return, no sustained steep section, a feasible cat route, a road within 1 km and at least three modeled days for four riders above the snow line. Only one vertical or return miss of at most 5 m with all other gates verified and clear can earn discretion. Capacity is a terrain estimate. Avalanche, legal access and permitting checks remain necessary.

Run `python scripts/snowrecon_colorado.py` from the project root. The builder caches public data under the SnowRecon cache directory and reconstructs both regions. A new download can reflect newer source data.
