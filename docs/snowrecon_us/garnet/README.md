# Garnet Range, Blackfoot and Gravelly terrain review

[Open the deck](index.html) · [Pre-query fits](fits.md) · [Per-window counts](report.json) · [Routed measurements and outlines](index.json)

**No strict passes or distinct pass sites.** One Avon assembly missed capacity. Thirty Blackfoot East alternatives failed the intermediate return. The cards show all routed options, including overlapping alternatives, using 28 distinct parcel keys. The near row appears first. No option qualified for discretion.

| Area | DNRC records | Screened | Private candidates | In terrain mask | Assemblies | Routed | Pass rows | Distinct pass sites |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Garnet and Blackfoot | 2,008 | 1,912 | 1,504 | 191 | 217 | 31 | 0 | 0 |
| Gravelly and Snowcrest | 180 | 140 | 34 | 4 | 3 | 0 | 0 | 0 |
| Total | 2,188 | 2,052 | 1,538 | 195 | 220 | 31 | 0 | 0 |

The 195 singles and 220 assemblies yielded 14 road exclusions, 316 gross relief exclusions, 53 above-floor exclusions and one option without usable elevation samples. Of the 31 remaining options, 14 were within 50 m of non-private fee land, including nine near USFS. None shared 75% of its mapped perimeter with USFS, BLM or state fee land. Source boundaries can differ between datasets, so an exact shared edge may be missing even where actual properties adjoin.

## Coverage and limits

* Published [the fit table](fits.json) before parcel acquisition in commit 25ee57dd. The Garnet reference point at 46.90, −113.30 is within #192. It was used only to confirm the fit. The fourteen search windows avoid those four earlier Garnet windows and all other windows in the [pinned overlap test](../../../tests/garnet_windows.json). These are bounded searches, not county-wide inventories.
* Only the shared 60 km snow model is used. Qualified windows get a second fit at each plot centroid. Blackfoot East had five eligible stations, so its floor and capacity are unverified. Its best measured 15–25° return was 116.89079142965647 m. No distance expansion or Panhandle changes were applied.
* The [Montana DNRC cadastral service](https://gis.dnrc.mt.gov/arcgis/rest/services/DNRALL/Cadastral/FeatureServer/0) returns only PARCELID, COUNTYCD, PropType and geometry for vacant land and improved property. A search envelope around connected USGS 3DEP terrain limits each query. No parcel request is needed if the terrain mask is empty. Screened counts require an unambiguous key, a valid single polygon, a centroid inside the window, a target county and enough DEM coverage for the view calculation.
* All PAD-US fee types except PVT exclude land with interior overlap. TIGER 2025 AIANNH intersections are excluded, including reservations. Adjacency and inholding are independent flags. The latter uses the union of coincident USFS, BLM and state fee boundary segments in UTM 12N, divided by the full perimeter after dissolving an assembly. Overlapping segments count once. Neither status grants permission to cross or ski on public land.
* The 10 m grid uses USGS 1/3 arc-second 3DEP tiles. The shared terrain mask starts one standard error below a qualified line and requires 150 m connected relief measured from at least that line. Unverified windows use raw relief. The Southwest Montana assembler tests singles, touching pairs and connected groups with at least 20 m shared edges and a 200 ha assembly cap. Roads use 2025 TIGER classes S1100, S1200 and S1400. A mapped road does not establish winter access.
* The screen applies shared US gates and discretion decisions at full measurement precision. A single eligible miss of at most 5 m requires verified snow and capacity and all other gates to pass. The deck reports the above-floor capacity of the four-rider model. Storm interval uses the nearest eligible station with a usable depth-event interval. Pass sites group rows that share any parcel, including transitive links.
* White lines trace the footprint, its component parcels and nearby boundaries from the queried cadastral pages within a 600 m buffer around the plot bounds. The context is incomplete outside those pages. The existing SnowRecon map shades steepness with Terrarium tiles. The screen itself uses 3DEP.

## Rebuild

Run from the repository root. Retain the cached inputs under `~/.cache/snowrecon/us` to reproduce the same source version. Refresh and publish the fit table before acquiring new parcel data.

```sh
python scripts/snowrecon_garnet.py fits
python scripts/snowrecon_garnet.py build
python scripts/snowrecon_garnet.py check
python -m pytest -q tests/test_snowrecon_garnet.py
node tests/garnet_browser.cjs
```
