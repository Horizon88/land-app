# Static source review · 2026-12-31

Both outcomes remain **unresolved**. The [registry lookup sheet](lookup.md) is pending. No new registry searches were made. No tier, parcel claim or national exclusion changed.

## Operating boundaries

The [USFS Clearinghouse catalog](https://data.fs.usda.gov/geodata/edw/datasets.php) timed out, and the [alternate catalog](https://www.fs.usda.gov/geodata/edw/datasets.php) returned 403. The [Hub search](https://hub.arcgis.com/api/search/v1/collections/dataset/items?q=USFS%20recreation%20special%20uses) and ArcGIS searches for recreation special uses, special use authorizations, ski area permits and ski area boundaries did not identify an authoritative downloadable permit layer for either area. [SkiAreaBoundaries](https://www.arcgis.com/home/item.html?id=2f10ab39b264467fb6c9aa4587cdd877) covers Colorado. Communications sites and general forest ownership cannot substitute for ski permits.

No qualifying dataset or release date could be verified for the 100 km clips. Operating boundary distances and the ≤5 m tests remain unknown. The previously measured OSM minima of 13481.578429800418 m in Deschutes and 40345.07726041519 m in Elko are context only. Proximity does not trigger exclusion.

## Elko planning

[State Lands](https://lands.nv.gov/) and ArcGIS searches for Nevada Elko land use, zoning and Elko County master plan did not identify a usable zoning or plat download. Connections to gis.nv.gov, geodata.nv.gov, geohub.nv.gov and nv-demography.nv.gov failed. The [Wayback index search](https://web.archive.org/cdx/search/cdx?url=elkocountynv.net/*master*plan*.pdf&output=json&filter=statuscode:200) returned no rows. A broader www-host query timed out. No snapshot date or georeferenced plan is available. A plan would still be approximate and could not replace recorded plats.

## USDA NAIP

The latest [NAIP catalog scenes](https://planetarycomputer.microsoft.com/api/stac/v1/search?collections=naip&bbox=-115.46,40.67,-115.41,40.72&limit=25) covering the three detections were acquired September 24, 2024 at 60 cm. The cards include local RGB crops and the unsigned imagery URL, bounding box, date and unrounded statistics. Each crop includes the clipped footprints and their surroundings. For each parcel, compare pixel centers in the union of detections with the outside 10 m ring. NDVI is the mean of (NIR − red) / (NIR + red) per pixel. Brightness is the mean of the three RGB channels. Differences are inside minus ring.

| Parcel | Crop | Interpretation |
|---|---|---|
| 7070007 | [Southeast](7070007.png) | Dark canopy and shadow obscure the outline. |
| 7080092 | [Northeast](7080092.png) | Separated mapped fragments at field edges. Nearby roof-like objects do not verify all intersections. |
| 7080117 | [Northwest](7080117.png) | Mixed objects near a track. The image does not resolve the small intersecting fragments reliably. |

Visibility is uncertain on all three. Keep the built-on flags and verify in the field. Spectral contrast cannot establish occupancy.

### Replay

The input [parcel snapshot](../../../data/snowrecon_us_nv_mt_lidar/elko_footprints.json) preserves just APNs and geometry from the [Nevada parcel service](https://arcgis.water.nv.gov/arcgis/rest/services/BaseLayers/County_Parcels_in_Nevada/MapServer/0). The four outlines were retrieved again solely to clip the static footprint data. No assessor or business registry searches were rerun. In a fresh RULE10_WORK directory, run `python scripts/snowrecon_us34_static.py inspect`, review the three crops and then run the same script with `publish` after the earlier card builds. The visual interpretations and unavailable-source notes are dated manual observations. Review them again if imagery or sources change. The acquisition script uses short-lived Planetary Computer tokens in memory and saves only unsigned references. The images are USDA NAIP public data.
