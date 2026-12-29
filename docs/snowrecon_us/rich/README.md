# Rich County and Monte Cristo

## Centroid snow fits before parcel acquisition

Shared 60 km US calibration. The full measurements and bounds are in [fits.json](fits.json).

| Window | Stations | R² | Floor (m) | Standard error (m) |
|---|---:|---:|---:|---:|
| Monte Cristo | 15 | 0.7762 | 2184.07 | 45.92 |
| Bear River Plateau | 15 | 0.8286 | 2210.57 | 35.34 |
| Garden City | 14 | 0.6214 | 2167.80 | 65.69 |
| Woodruff | 24 | 0.2986 | Unverified | — |

## Results

**10 passing rows, 10 distinct pass sites.** No published rows share a county and parcel ID. The [deck shard](plots.json) has full measurements and member polygons. The [screening counts](report.json) break down each window by county.

| Window | Records | Potentially private | Terrain filter | At floor or above | Pairs | Routed | Passes |
|---|---:|---:|---:|---:|---:|---:|---:|
| Monte Cristo | 959 | 523 | 277 | 261 | 162 | 86 | 9 |
| Bear River Plateau | 1121 | 514 | 128 | 119 | 138 | 13 | 1 |
| Garden City | 1305 | 588 | 37 | 12 | 18 | 0 | 0 |
| Woodruff | 127 | 110 | 110 | Unknown | 18 | 26 | 0 |

The additional five cards include one discretion return (145.7985591868487 m, short by 4.2014408131513 m), one capacity near miss and three unverified Weber parcels in Woodruff. None counts as a pass. No Cache parcel survived the route and capacity checks.

## Terrain passes

| Parcel ID | Latitude | Longitude | Acres | Above floor (m) | Return (m) | Road (m) | Four-rider days |
|---|---:|---:|---:|---:|---:|---:|---:|
| 12-17-000-0002 | 41.429475 | -111.413465 | 519.3 | 303.20 | 181.02 | 0.00 | 4.33 |
| 12-30-000-0001 + 12-30-000-0002 | 41.400836 | -111.427915 | 430.6 | 293.17 | 160.55 | 395.38 | 4.44 |
| 12-29-000-0001 | 41.400709 | -111.412363 | 593.0 | 316.25 | 167.50 | 0.00 | 6.60 |
| 12-16-000-0002 | 41.428618 | -111.391111 | 472.5 | 269.31 | 165.67 | 398.97 | 5.60 |
| 17-22-000-0001 | 41.503008 | -111.356445 | 638.2 | 196.62 | 153.49 | 0.00 | 6.35 |
| 12-11-000-0002 + 12-11-000-0007 | 41.445103 | -111.355407 | 437.3 | 189.24 | 170.00 | 0.00 | 7.32 |
| 26-24-000-0001 | 41.674531 | -111.33188 | 411.2 | 191.65 | 171.58 | 0.00 | 4.67 |
| 17-20-000-0001 + 17-20-000-0003 | 41.504807 | -111.39645 | 441.1 | 241.94 | 167.80 | 0.00 | 3.85 |
| 07-05-000-0002 | 41.372106 | -111.412094 | 617.5 | 221.46 | 175.94 | 0.00 | 5.34 |
| 12-27-000-0001 | 41.400906 | -111.373319 | 637.9 | 228.82 | 168.95 | 0.00 | 4.76 |

## Method and limits

* UGRC supplied only PARCEL_ID and geometry for Rich, Cache and Weber. Counts include records intersecting each envelope and can repeat at edges. Search polygons must be unambiguous, at least ten acres, centred in the window and covered by the DEM. Every finalist ID is checked countywide without an area or window filter.
* Reject intersections with 2025 TIGER AIANNH and more than 1% combined PAD-US fee overlap across all types except PVT. An edge within 50 m signals possible adjacency only. These proxies cannot verify private title, availability, wilderness or roadless restrictions, permits, or legal winter access.
* At 20 m USGS 3DEP resolution the first filter retains connected terrain reaching 150 m above the window floor from cells at or above the floor minus one standard error. Woodruff uses gross relief and keeps unknown snow evidence. Eligible parcels may pair within a county and window along at least 30 m of shared edge. Pairs are capped at 200 ha. The cap does not apply to singles.
* The common US module evaluates the local calibrated snow fit, four-rider capacity on 15–35° terrain above the floor, TIGER road proximity, sustained steepness, intermediate return and cat route. Only a single measured shortfall within the shared five-metre margin with all other gates verified qualifies for discretion. Route models cover the full parcel. The storm interval uses the closest qualified reporting station to the window centre. The separate 12-rider estimate uses whole-site terrain.
* A pass is a terrain screen. The three-day capacity minimum does not guarantee coverage until the next storm.

## Rebuild

Run `python scripts/snowrecon_rich.py fits` first and publish that table before `python scripts/snowrecon_rich.py screen`. Spatial caches stay in `~/.cache/snowrecon/us/rich/`. Run `python scripts/snowrecon_rich.py check` for validation, then `node scripts/check_rich_browser.cjs` for the 390 and 1280 px deck checks. The dedicated hash uses the Western card and map.
