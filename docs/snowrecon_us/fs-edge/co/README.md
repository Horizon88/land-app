# Colorado forest-edge preflight

**Parcel screening stopped at the operating-area check.** Thirteen of the 15 ski areas cleared R0. Wolf Creek and Monarch Mountain had enough stations within 60 km, but neither fit reached the minimum r² of 0.40. Their snow floors remain unverified. This result says nothing about whether suitable private parcels exist.

| Ski area | OSM way | Stations | r² | R0 floor |
| --- | --- | ---: | ---: | --- |
| Wolf Creek | [530503256](https://www.openstreetmap.org/way/530503256) | 8 | 0.04498241959633608 | Unverified |
| Monarch Mountain | [308152532](https://www.openstreetmap.org/way/308152532) | 6 | 0.2715035976728727 | Unverified |

[All 15 controls](controls.json) include OSM polygon versions, centroids, USGS 3DEP base and top elevations, fit statistics and measured vertical above the fitted floor where available. The operating-area check uses the shared R0 floor test on closed winter sports ways from the [Geofabrik Colorado extract](https://download.geofabrik.de/north-america/us/colorado.html) (© OpenStreetMap contributors, ODbL). It requires every area to reach at least near.

[Grid fits](fits.json) cover the 78 cells intersecting the 20 mountain counties from Census TIGER/Line 2025. The grid uses 0.32° latitude by 0.40° longitude with the northern row clipped at 41° N. The Colorado builder fits the cell centres using the cached station inventory and NOAA GHCN daily observations. It adds Colorado to the station selection only in memory.

[Cell outcomes](report.json) account for 35 cells without a verified floor and 43 with a fitted floor blocked by the statewide control check. [County sources](sources.json) are all unchecked. No parcel requests, lidar claims or new cards were made.

Run `python scripts/snowrecon_fs_edge_co.py` from the repository root with the shared station inventory already cached. The builder writes fits first, reads 3DEP windows for the controls, and stops for a fresh county assessment if a future run clears all controls.
