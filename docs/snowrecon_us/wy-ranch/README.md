# Bear River Divide and Absaroka east front

[View the three failed examples](index.html) · [Full precision fits](fits.json) · [Screening report](report.json) · [Cards and linework](index.json)

No plot qualified. All three windows produced zero passes, zero distinct passing sites, zero discretion, zero near and zero unverified cards. No measured option in either Absaroka window reached its fitted snow line. Two Wapiti options lacked usable elevation samples and are excluded from that conclusion.

## Snow-line fits

The [pre-acquisition table](https://github.com/Horizon88/land-app/blob/9d1e1949/docs/snowrecon_us/wy-ranch/fits.json) uses 60 km SNOTEL fits. The screen refits at each option centroid with the same radius. Diagnostics at larger radii do not affect any tier.

| Window | Centre (lat, lon) | Stations | R² | Floor ± standard error (m) |
|---|---|---:|---:|---:|
| Bear River Divide | 41.95, −110.85 | 7 | 0.6923 | 2,236.43 ± 64.45 |
| Sunlight | 44.70, −109.55 | 11 | 0.6014 | 2,341.12 ± 104.01 |
| Wapiti | 44.45, −109.45 | 8 | 0.6626 | 2,542.96 ± 75.37 |

## Screen

| Window | Records | Screened parcels | Public exclusions | Private candidates | Assemblies | Options with positive supported vertical | Options reaching 150 m above floor |
|---|---:|---:|---:|---:|---:|---:|---:|
| Bear River Divide | 388 | 31 | 24 | 7 | 0 | 3 | 0 |
| Sunlight | 50 | 44 | 36 | 8 | 7 | 0 | 0 |
| Wapiti | 1,063 | 1,038 | 125 | 913 | 1,251 | 0 | 0 |
| Total | 1,501 | 1,113 | 185 | 928 | 1,258 | 3 | 0 |

Binding gates count the first exclusion for each option. The shared prefilter rejected 6 Bear River Divide options, 15 Sunlight options and 1,820 Wapiti options for raw relief. Another 342 Wapiti options fell below the supported vertical prefilter. Two had no usable sample. Only one Lincoln parcel reached normal route testing.

**Lincoln 24183620000200** has 148.79053677964066 m of supported vertical, 1.20946322035934 m under 150 m. Its 15–25° return measures 57.73153958588409 m and its four-rider capacity is 0.4638812951910143 days. Those additional misses rule out discretion.

The report counts normal route tests in `routed`. Where none survive, the deck shows one additional failed example with the greatest supported vertical, breaking ties on relief. Each example runs through the same complete evaluator. The report's `tiers` count displayed cards. Its `binding_gates` cover all options, including early exclusions. Passing rows sharing any parcel would count as a single site, including transitive links.

## Sources and limits

* The three windows use the Southwest Montana grid. The builder rejects positive-area overlap with Wave 2, Bighorns/Snowy, Rich and Bear River Idaho before fetching data.
* The [Wyoming 2026 parcel service](https://services3.arcgis.com/r0iJ85SKZ4zAzz3P/arcgis/rest/services/Wyoming_Parcels_for_2026/FeatureServer/0) is filtered by county. Queries request only parcelnb and geometry, with stable paging and count checks. All 388 Divide records were in Lincoln. Uinta returned zero. Lincoln repeats IDs, so the builder queries all parts of each valid ID county-wide and dissolves them before screening. Park IDs are unique within each window. The screen requires a valid single polygon, a unique 14-digit key and a centroid inside the window. Areas come from UTM 12N geometry.
* The [USGS PAD-US 4.0 Wyoming archive](https://www.sciencebase.gov/catalog/item/652d4f80d34e44db0e2ee45c) is pinned by SHA-256. Any interior overlap with a non-private fee polygon excludes the parcel. TIGER 2025 AIANNH intersections are excluded. Remaining parcels are private-land proxies. Title and availability are unverified. A 50 m adjacency flag does not establish access.
* USGS 3DEP 1/3 arc-second tiles are projected onto a 10 m grid. The study requires room for a 1 km viewshed. Southwest Montana assembly logic tests singles, pairs and selected connected triples with at least 20 m of shared edge and at most 200 ha per assembly. The triple search is not exhaustive.
* Shared US gates use the four-guest private tracked model, a three-day capacity minimum, the measured cat route, 150 m each for supported vertical and intermediate return, a 1,000 m road limit and the sustained steepness test. Only one eligible miss within 5 m may qualify for discretion. The map shades Terrarium slopes separately from the 3DEP screen. TIGER 2025 roads measure proximity. Winter access is unknown.

## Rebuild

Run from the repository root with the project dependencies. Preserve the matched inputs in `~/.cache/snowrecon/us/wy-ranch` and the shared weather cache. Publish the fits before running the parcel screen.

```sh
python scripts/snowrecon_wy_ranch.py fits
python scripts/snowrecon_wy_ranch.py build
python scripts/snowrecon_wy_ranch.py check
python -m pytest -q tests/test_snowrecon_wy_ranch.py
```
