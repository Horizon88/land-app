# Western parcels, second screen

Open [Western parcels](../../index.html#snowrecon-west-us). The first and second screens share a tab and retain distinct IDs. The Wave 2 badge reports terrain suitability only. A plot may combine several parcels. No title, availability, right of way, winter maintenance or permission to use adjoining land has been established.

## Coverage and counting

The windows in `scripts/snowrecon_wave2.py` sample mountain margins, without claiming county-wide coverage. The Custer County Sawtooth query returned no public geometry and the alternate county download required registration. The additional Snake River benches query returned no matching records. Neither is included in the screened total.

Parcel services are Montana DNRC cadastre, Public Idaho Parcels for Teton, Blaine and Fremont parcel services, and Wyoming Parcels for 2026. Queries request only parcel identifiers and shapes. The source predicates use tax classifications, assessed values or real-property codes as available. They are proxies for private land. Exclude ambiguous IDs, invalid boundaries, parcels below 80 projected acres, centroids outside the window, incomplete DEM margins, previous Western parcel IDs or intersections and more than 1% mapped PAD-US fee overlap.

In [plots.json](plots.json), each zone records the remaining single parcels as `screened`. Count singles and connected pairs and triples with at least 150 m gross relief as `relief_options`. Each connection requires 50 m of shared boundary. Assemblies must form a valid polygon without overlapping interiors. The `evaluated` count follows the above-floor filter and includes unknown floors. Display only passes, near misses and unresolved fits, taking the best available combination first and never reusing a parcel. Within each tier prefer at least 250 m relief, then a USFS or BLM edge, then score. PAD-US proximity means within 50 m. Other public edges are recorded separately.

## Interpretation

* USGS 3DEP at approximately 20 m supports relief and routes. Gross relief is truncated to whole metres as in the first screen. Above-floor vertical uses unrounded elevations and is displayed to tenths. Terrain routes use the full footprint and may extend below the snow floor. Check co-location before relying on any route.
* Fit NOAA GHCN observations matched to SNOTEL within 60 km of each centroid against the shared McCall calibration. Require at least six stations, positive slope and R² of at least 0.4. Display standard error. An insufficient fit leaves floor and active capacity unknown. A known floor requires 150 m vertical above it and positive 15–35° area above it.
* Require a 150 m vertical 15–25° return, no sustained slope above 35°, a feasible cat route, a Census TIGER road within 1 km and at least three days of terrain. Capacity from 2.25 to under three days qualifies for review only. White lines show the individual cadastral boundaries within the plot. Exclude hard failures in other gates. T-bar and tracked routes are additional feasibility indicators.
* The active 3–5 day model uses four riders, six laps per day, 8 m tracks, 22° nominal descent and half the eligible area. The gross 12-rider pilot is separate. Storm intervals use the nearest qualifying station to the window centre, averaging gaps between distinct 10 cm snow-depth gains over December–March winters with at least 110 observed days. Consecutive gains form one event. Missing days break the sequence. Storm cadence affects rank, without guaranteeing replenishment.
* The score gives up to 30 points for road proximity, 15 each for floor and return, 8 each for relief and cat efficiency, 10 for capacity, 5 for refill coverage, 4 for tracked or lift feasibility, 3 for USFS proximity and 2 for sightlines. Sustained steepness costs 20 points.

## Reproduction

Run `python scripts/snowrecon_wave2.py` from the repository root. The builder reuses local layers in `.west/wave2` and the shared weather cache. A fresh download may differ as public services change. It uses the shared US gates when installed and includes the matching Wave 2 subset from a8338d6c for independent builds. Run `python scripts/snowrecon_wave2.py --check` for offline schema, input hashes, gate consistency, duplication, area and centroid checks. The per-zone overlap lists describe exclusions against the first Western deck.

The identified first-screen returns within the band are recalibrated from their original 3DEP grids. Adjustments are keyed to the original Western card so existing links remain stable and the parcel is not added twice. Only a verified floor and passing capacity can qualify a first-screen adjustment.

## Five-metre discretion

One observed miss of up to 5 m in relief, above-floor vertical or the 15–25° return can be included by discretion. The gate remains false and the card shows its measured value and exact deficit. A second failed gate or any larger miss excludes the plot. Missing snow evidence remains explicitly unverified, including the dependent capacity estimate. A discretionary plot never counts as a pass. Return and gross relief use the original Western screen's whole-metre measurements. Above-floor misses retain the full computed value.

The input manifest pins the frozen gate module and configuration. Validation compares every frozen setting with the installed shared gates. Only the discretion margin may be absent in the shared configuration, in which case the frozen margin applies.
