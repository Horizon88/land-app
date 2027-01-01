# Park and Carbon counties · 1 January 2027

[Phone view](index.html) · [Park dossier](../discretion-mt/park-49052034401010000.md) · [Unsent packet](packet.md)

## Park County

The [native descent sweep](../sweep100/park.json) remains unchanged. The mapped cat route and descent both avoid sustained steep sections. The return is 2.1502685546875 m short. Rule 10 and legal winter access remain unresolved. No new claim or tier.

The [operating screen](control.json) uses the pinned OpenSkiMap operating features within 100 km of the pair. [Additional comparisons](supplement.json) cover the known Yellowstone Club controls, Moonlight Basin subdivision records and the Wyoming part of the search. Only complete comparisons can resolve a match. No registry details are published. The [winter chain](winter.json) uses the earlier route lengths and the [fresh 12 m centreline intersections](road.json). Buffer lengths can overlap. The preserved road vertices give a total differing from the earlier aggregate by less than a micrometre. Only the designated winter highway segment counts.

## Carbon County

**All eight windows are pending_lidar_final.** The first layout below has the strongest 10 m drop, 418.36767578125 m. The [source ledger](windows.json) includes the lot sets, bounds, flags, own fits, distances and product URLs. The [Red Lodge Mountain check](red-lodge.json) found no overlap and no match among 15 complete reference records. Indirect control remains unresolved. No substitute was eligible for final measurement.

| #660 grid | Missing native cells | Valid | Phase 6 LPC tile envelopes |
|---|---:|---:|---:|
| MT-33F82FDA3E764613 | 2172409 | 0 | 12 |
| MT-3487D810F54ABE53 | 1342915 | 0 | 6 |
| MT-D15B6D2C84E7109C | 669637 | 0 | 6 |
| MT-ADC79DEE8570A442 | 1260455 | 0 | 9 |
| MT-1F7456D9284327B0 | 1343289 | 0 | 6 |
| MT-76FB8BF963302116 | 1834092 | 0 | 9 |
| MT-001A269C59FF6FBF | 1327470 | 0 | 9 |
| MT-E87AFC619766FE7A | 1264991 | 0 | 9 |

| Source and year | Coverage across the eight windows | Finding |
|---|---|---|
| [USGS 3DEP Phase 5 D23](https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1m/Projects/MT_Statewide_Phase5_D23/TIFF/USGS_1M_12_x63y500_MT_Statewide_Phase5_D23.tif) | Same indexed tile in all eight | No valid cells on required footprints. No second DEM in the dated query. |
| [MSDI 2019 Carbon Stillwater QL1](https://ftpgeoinfo.msl.mt.gov/Data/Spatial/MSDI/Elevation/Lidar/Projects/CARBON_2019_CarbonStllwtr/Mosaics/) | Inventory polygons cover 100% of each window | Both independent controls failed |
| [MSDI 2023 Carbon Stillwater flood QL1](https://ftpgeoinfo.msl.mt.gov/Data/Spatial/MSDI/Elevation/Lidar/Projects/CARBON_2023_CrbnStllwtrFld/Mosaics/) | Inventory polygons cover 100% of each window | Both independent controls failed |
| [MSDI Phase 6 D24 QL2](https://msl.mt.gov/geoinfo/msdi/elevation/index) | 100% project bounds, in progress, collection year absent | No DEM link or complete control window in the Phase 5 reference search |
| [USGS LPC](https://tnmaccess.nationalmap.gov/api/v1/products) | 16 distinct Phase 6 D24 tile envelopes across the union | No Phase 5 cloud. Different acquisition lacks two controls. No ground coverage or cell tolerance inferred. |
| [County GIS](https://carbonmt.gov/gis-addressing/) and [open data](https://maps-carbonmt.hub.arcgis.com/) | Portal and catalog checked, HTTP 200 | No additional qualifying DEM identified |

The first individual LPC request succeeded. A subsequent request returned an application error. The complete dated [union query](carbon-requests.json) supplied the inventory. Product envelopes are intersected per window and are only an index of potential coverage. Same-project LAZ would require ≥99% coverage and every control-cell error ≤0.5 m under #463.

### Measured differences from the reference, metres

| QL1 survey | Control | Vertical | Return | Steep class |
|---|---:|---:|---:|---|
| 2019 | 1 | −1.336181640625 | +0.0159912109375 | unchanged |
| 2019 | 2 | −0.97216796875 | −2.6007080078125 | unchanged |
| 2023 | 1 | −0.852294921875 | +3.02392578125 | unchanged |
| 2023 | 2 | −0.824462890625 | −5.834716796875 | unchanged |

The [paired checks](controls.json) use complete 240 × 240 m USGS reference windows inside each project. Select the farthest non-overlapping pair before reading state elevations. The 240 m search stride yielded only one option in 2023, so a 30 m stride supplied eleven options. The [state archive](https://ftpgeoinfo.msl.mt.gov/Data/Spatial/MSDI/Elevation/Lidar/Quads/45109a3.zip) supplied both CRC-checked HFDEM members. The existing comparison uses 6,400 aligned analysis cells per control. Both absolute differences must be ≤0.5 m and steep class must agree in both windows.

## Audit

[Park requests](park-requests.json) · [Control requests](control-requests.json) · [Carbon requests](carbon-requests.json) · [Reference and 2019](products-requests.json) · [2023](second-requests.json). Matching disk logs record cleanup. The HTTP 403 forest page was left closed. The static MVUM file timed out. No contact, registration or records request.

Offline checks use `.venv/bin/python -m pytest -q tests/test_park101.py` and `NODE_PATH=.west/node_modules node tests/park101_browser.cjs`.
