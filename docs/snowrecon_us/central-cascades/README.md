# Oregon Central Cascades

## Preflight · 28 December 2026

Before requesting parcels, ran the shared US snow-line fit at the centroid of each search window on 7c53cb6d. All qualified with the default 60 km radius. Values below are display precision. Screens use unrounded measurements.

|Window|Latitude|Longitude|Stations|R²|Floor (m)|SE (m)|
|---|---:|---:|---:|---:|---:|---:|
|Lane|43.915|-122.225|13|0.624|1405.69|64.04|
|Lane south|43.485|-122.43|11|0.636|1498.92|70.80|
|Klamath north|43.625|-121.77|10|0.414|1536.87|110.15|
|Linn|44.48|-122.225|10|0.425|1424.09|131.17|
|Marion|44.865|-122.225|10|0.678|1335.08|64.03|
|Jefferson|44.56|-121.6|11|0.445|1426.73|121.70|

Reference fits reproduced the plan at Willamette Pass (11 stations, R² 0.636, 1498.92 ± 70.80 m), Santiam/McKenzie (11, 0.464, 1405.22 ± 106.00 m) and Metolius (10, 0.425, 1424.09 ± 131.17 m).

## Additional county edges · preflight

The first five county inventories yielded just two parcels at the elevation screen. Before requesting adjoining taxlots, checked the county edges below. These use separate county layers within the same search footprint where county lines cross the windows. The Deschutes edge starts at 44.38° N on the boundary of the previous scan. No search area extends into a prior deck.

|Window|Latitude|Longitude|Stations|R²|Floor (m)|SE (m)|
|---|---:|---:|---:|---:|---:|---:|
|Deschutes north|44.56|-121.60|11|0.445|1426.73|121.70|
|Lane west|43.685|-122.775|6|0.922|1400.02|47.90|
|Klamath crest|43.625|-122.075|11|0.636|1498.92|70.80|
|Lane divide|44.31|-122.225|11|0.464|1405.22|106.00|
|Linn crest|44.55|-121.78|11|0.445|1426.73|121.70|

The northern Blue Mountains backup fit (45.78, −118.325) had only five stations and was dropped before any parcel requests.

## Results

**0 passes, 0 distinct pass sites, 0 discretion, 0 near and 0 unverified cards.** The 11 county queries returned 15,099 records before centroid, area and geometry checks. That figure counts service records, including features crossing query boundaries. It is not a distinct parcel count. In-window single polygons of at least 40 acres entered the screen.

|County|Screened|Tribal exclusions|Public exclusions|Private candidates|Elevation screen met|Assemblies|Failed final gates|
|---|---:|---:|---:|---:|---:|---:|---:|
|Lane|1,284|0|683|601|0|0|0|
|Linn|777|2|323|452|2|0|2|
|Marion|246|0|145|101|0|0|0|
|Jefferson|263|49|102|112|0|0|0|
|Deschutes|21|0|5|16|0|0|0|
|Klamath|7|0|4|3|0|0|0|
|Total|2,598|51|1,262|1,285|2|0|2|

TIGER 2025 tribal and trust boundaries including Warm Springs are excluded at any intersection. Every PAD-US fee classification except private counts toward the 1% overlap limit, including state forest. Remaining parcels are candidates only. Verify title, winter access and sale status independently.

The early screen requires 150 m of vertical above the window floor minus one standard error. Pairs must share at least 30 m of boundary and total at most 200 ha. Both qualifying singles were individually larger than 200 ha. Final measurements use the local 60 km fit, 20 m resampled USGS 3DEP terrain and TIGER roads. Passing configurations sharing a taxlot count as one site, including transitive links.

### Final exclusions in Linn County

These are screening evidence only. Neither appears as a candidate. Values below are for display. Gates use the measurements before rounding.

|Taxlot|Centroid (lat, lon)|Relief m|Floor m|Above floor m|Return m|Road m|Capacity days|Longest run over 35°|
|---|---|---:|---:|---:|---:|---:|---:|---:|
|10S04E00 03900|44.704336, −122.326397|401.93|1298.13|145.29|185.03|0|5.53|144 m|
|12S04E00 01100|44.539073, −122.295360|602.60|1285.54|233.28|87.75|653.90|1.95|237 m|

Both fail sustained steepness. The first also misses above-floor vertical by 4.71 m. A snow-floor miss cannot qualify for discretion. Only relief or return can qualify, and all other gates must pass. The second also misses the return and capacity gates.

## Reproduction

Run the following from the repository root with the SnowRecon Python dependencies. Use a fresh cache for changed sources or search windows. The builder uses the shared US gate configuration and the existing Cascades terrain and map helpers.

```sh
python scripts/snowrecon_central_cascades.py fits
# Publish and check the fits before continuing.
python scripts/snowrecon_central_cascades.py fetch
python scripts/snowrecon_central_cascades.py screen
python scripts/snowrecon_central_cascades.py publish
```

The public county taxlot layers are listed in the builder. Each parcel query requests geometry and one field only. Lane uses `maptaxlot`, Linn `PIN`, Marion `TAXLOT`, Jefferson `MapTaxlot`, Deschutes `TAXLOT` and Klamath `MAPTAXLOT_`. The Jefferson hosted directory required authentication, so the scan used the public Jefferson County Taxlots layer. Each window count matched the distinct service object IDs and the returned batch totals. The final Lane run used the Lane Geographic Data Consortium public view, replacing an older copy across all four Lane windows. ArcGIS layer edit dates were December 2026 for Lane, Jefferson, Linn, Deschutes and Klamath, and September 2025 for Marion. These are service edit dates, not guarantees of survey currency. Raw geometry stays under `~/.cache/snowrecon/us/central`.
