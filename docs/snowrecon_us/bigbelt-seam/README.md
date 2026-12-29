# Big Belt seam, Bangtail and Centennial east

Open `#snowrecon-bigbelt-seam` in Plot Swipe. **No new passes, discretion, near or unverified results.** The map retains the highest-scoring rejected example from each routed window. All 31 routed candidates were in Bangtail. All lacked 150 m of vertical above the centroid snow line. Other gates can fail too.

## R0 fits and screening

| Window | Stations | R² | Floor ± SE (m) | Screened | Private | Reach floor | In mask | Assemblies | Routed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Big Belt east | 7 | .82 | 2050 ± 53 | 172 | 124 | 0 | 0 | 0 | 0 |
| Southeast south | 6 | .43 | 2142 ± 119 | 206 | 164 | 0 | 1 | 0 | 0 |
| Far southeast | 9 | .54 | 2129 ± 77 | 221 | 192 | 0 | 0 | 0 | 0 |
| Bangtail | 6 | .47 | 2131 ± 115 | 305 | 277 | 21 | 31 | 39 | 31 |
| Centennial MT east (backup) | 14 | .44 | 2124 ± 95 | 34 | 11 | 0 | 11 | 14 | 0 |
| Total | | | | 938 | 768 | 21 | 43 | 53 | 31 |

The far southeast center includes station 919:MT:SNTL at 58.75 km. Leaving it out reproduces the planning reference (8 stations, R² .56, 2119 ± 83 m). The screen uses all nine qualifying stations within 60 km. No diagnostic variant changes a decision.

The fit centers are unchanged. The two southern Big Belt footprints exclude the North Bridger intersection between 46.20° and 46.24° N. See [fits](fits.json) for the actual query polygons and [report](report.json) for all counts. The six previous passing rows remain in the Swan deck. A shared parcel collapses pass rows into one site. The also_in field lists earlier passing plots within 1 m.

## Method and rebuild

Run `python scripts/snowrecon_bigbelt.py fits` before `python scripts/snowrecon_bigbelt.py build`. The builder checks prior coverage before acquisition. Its cache lives outside the repository under ~/.cache/snowrecon/us/.

- DNRC vacant and improved polygons return only PARCELID, GISAcres and geometry. The 1,092 records match counts per query. Screen unique valid single polygons by centroid and 1,050 m DEM coverage buffer. County comes from TIGER 2025 boundaries. Exclude tribal intersections and any positive-area overlap with non-PVT fee polygons in [PAD-US 4.0 Montana](https://www.sciencebase.gov/catalog/item/652d4f80d34e44db0e2ee45c).
- Reach floor counts private polygons with at least one cell reaching the window fit. The separate SW Montana mask includes connected terrain starting one SE below the fit with at least 150 m of relief above it. The mask can include lower parcels. The 10 m grid uses USGS 3DEP one-third arc-second tiles.
- Screen in-mask singles and adjacent pairs and triples from the shared 20 m edge and 200 ha assembly search. Of 96 candidates, 34 exceed the TIGER road limit and 31 more miss the raw relief prefilter. Winter maintenance, permission, title and availability are unknown.
- Shared Western ranking applies the standard US evaluator at each candidate centroid. It uses the four-guest tracked model, three days of capacity, the 1 km road limit, steepness and transport checks, and 150 m each of supported vertical and intermediate return. The configured 5 m discretion rule never creates a pass. The report counts the first binding gate per failure.
