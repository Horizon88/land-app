# Bear River Range and Pioneer Mountains

## Pre-cadastral fits

Shared 60 km fits at window centres. Full precision and bounds are in [fits.json](fits.json). Reference fits reproduce the plan to the nearest metre. The initial nine fits were published in e8412670. The expansion adds Hyndman, Bellevue and Carey before querying them and uses the Blaine portion of the original Pioneer window because the Custer source was empty.

| Window | County | n | R² | Floor (m) | SE (m) |
|---|---|---:|---:|---:|---:|
| Bloomington | Bear Lake | 12 | 0.8710 | 2172.75 | 26.66 |
| Paris | Bear Lake | 11 | 0.8713 | 2175.38 | 29.13 |
| Georgetown | Bear Lake | 11 | 0.5643 | 2161.00 | 53.06 |
| Preston | Franklin | 11 | 0.8793 | 2169.27 | 26.88 |
| Soda Springs | Caribou | 6 | 0.4939 | 2146.29 | 67.15 |
| Pioneer | Blaine | 9 | 0.4152 | 2179.11 | 132.74 |
| East Fork | Blaine | 10 | 0.5395 | 2153.85 | 114.97 |
| Little Wood | Blaine | 8 | 0.5207 | 2238.30 | 109.33 |
| Hyndman | Blaine | 12 | 0.5778 | 2181.09 | 94.84 |
| Bellevue | Blaine | 8 | 0.5576 | 2201.18 | 114.36 |
| Carey | Blaine | 4 | 0.9577 | unverified | unverified |
| Antelope | Butte | 7 | 0.6330 | 2318.36 | 78.95 |

## Screening results

The nine searched windows returned 1,472 records with 1,367 unique parcel keys. A parcel can intersect more than one query envelope. Only the window containing its centroid can advance it. The 33 options include overlapping alternatives. There were **zero passing rows and zero distinct pass sites**. No discretion, near or unverified rows survived. The Western tab loads [the empty shard](plots.json) without changing the existing cards. See [the rejection evidence](report.json) for unrounded measurements.

| Window | Records | Private proxy | Mask hits | Assemblies | All relief options | First failure |
|---|---:|---:|---:|---:|---:|---|
| Bloomington | 262 | 104 | 5 | 1 | 3 | Above-floor vertical |
| Paris | 8 | 2 | 2 | 0 | 1 | Above-floor vertical |
| Georgetown | 820 | 535 | 17 | 6 | 18 | Above-floor vertical |
| Pioneer | 0 | 0 | 0 | 0 | 0 | — |
| East Fork | 80 | 10 | 3 | 2 | 5 | Above-floor vertical |
| Little Wood | 44 | 4 | 1 | 0 | 1 | Above-floor vertical |
| Hyndman | 0 | 0 | 0 | 0 | 0 | — |
| Bellevue | 83 | 41 | 0 | 0 | 0 | — |
| Carey | 175 | 48 | 48 | 1 | 5 | Intermediate return |
| **Total** | **1,472** | **744** | **76** | **10** | **33** | **28 vertical, 5 return** |

East Fork had the best measured above-floor vertical at 132.3827753566561 m. Carey's fit remains unverified with four stations. Even without a snow mask, its best 15–25° return measured 126.44955784786589 m. Both miss by more than the configured discretion margin. No option reached the vehicle, sustained pitch or capacity checks. Missing values are unmeasured.

## Coverage and method

* Bear Lake uses [Idaho statewide layer 7](https://services1.arcgis.com/CNPdEkvnGl65jCX8/arcgis/rest/services/Public_Idaho_Parcels_/FeatureServer/7). The public-status and assessment-category columns are empty. Positive land value is a server-side filter. Blaine uses [county polygons](https://services9.arcgis.com/5rkKDrGuFJxI7V5b/arcgis/rest/services/Blaine_County_Parcel_Data/FeatureServer/0) filtered for positive taxable value. Only the field lists in the script are requested. Tax status plus the land exclusions is a private-land proxy. Title and winter access remain unverified.
* Franklin, Caribou, Custer and Butte returned zero statewide records. The Franklin and Caribou county services found in the ArcGIS catalogue were marked secured. Preston, Soda Springs and Antelope have fits only. No coverage is claimed for Custer.
* A connected 20 m USGS 3DEP region must reach 150 m of relief using the shared threshold. For qualified fits the mask starts one standard error below the fitted line and vertical starts at the line. The bounding envelope reduces requests. A subsequent mask intersection removes parcels outside that terrain. The private proxy count also requires a valid, unambiguous parcel of at least 20 acres inside the DEM buffer. Any positive area of non-private PAD-US fee overlap excludes a parcel, as does a TIGER 2025 AIANNH intersection. USFS and BLM proximity within 50 m is flagged. TIGER road proximity does not establish legal access.
* Singles and connected pairs or triples are tested. Each connecting edge must be at least 50 m. Assemblies are capped at 200 ha. The shared gates use full-precision measurements and a new fit at each option centroid when the window qualifies. A single miss of at most 5 m requires all other gates to pass. Only strict passes count. Pass rows sharing any parcel key are grouped transitively. The storm interval uses the nearest eligible station within the shared radius at the window centre.
* The overlap test checks all twelve windows against one another and 206 prior windows pinned by commit in [the test fixture](../../../tests/bear_river_windows.json). No positive area overlaps were found.

## Reproduction

Run from the repository root with the project dependencies.

1. Run `python scripts/snowrecon_bear_river.py fits` and publish the table before parcel acquisition.
2. Run `python scripts/snowrecon_bear_river.py screen` to verify the fits, acquire missing inputs and rebuild. The local cache is `~/.cache/snowrecon/us/bear-river`. Retain it to reproduce the same source pages.
3. Run `python scripts/snowrecon_bear_river.py check` and `python -m pytest tests/test_snowrecon_bear_river.py` for offline checks.
