# Mineral evidence · 30 December 2026

The search covers 172 distinct lots in 145 layouts. It includes the 141 earlier title layouts plus Benewah and three Washington layouts with separate diligence evidence. Benewah and Boundary use the Idaho shapes pinned in the title builder. Their card lines appear when those decks are installed. No site was cleared for private mineral title. No terrain tier changed.

## Two additional GLO section matches

I queried [BLM GLO Advanced Search](https://glorecords.blm.gov/s/advanced-search) by state, meridian, township, range and section in the Patents category. I checked the complete descriptions at 100 rows per page. The lot records contain the search URLs, document URLs, page numbers and counts.

* Lot `49025805301010000` has 99.978% of its area in Montana principal meridian T8S R6E section 5. [SER-358631](https://glorecords.blm.gov/s/advanced-search#/searchresults?documentid=13258166889599564615) includes that section.
* Lot `49034101301010000` has 99.983% in T7S R6E section 1. Both SER-358631 and [SER-MTMTAA 005081](https://glorecords.blm.gov/s/advanced-search#/searchresults?documentid=10924863857808667329) include that section.

Both documents are Northern Pacific railroad grants. The GLO index marks no mineral reservation on either. Neither document resolves the mismatched MLRS cash-entry references. The new matches stand separately in `title_history.plss_followup`.

I intersected the lot polygons with [BLM CadNSDI survey sections](https://gis.blm.gov/arcgis/rest/services/Cadastral/BLM_Natl_PLSS_CadNSDI/MapServer/2), measured area in EPSG:5070 and kept every intersecting section. Repeating the earlier test against those keys reproduces all 29 earlier matches. Only 16 matched a largest section. The other 13 matched smaller sections only. The mineral reservation flag means at least one matching historical document marked yes, no matching document marked yes among known flags, or unknown when no flag was available. It does not establish which portion of the modern parcel the patent covers.

## What to verify before relying on the land

Eight authorized federal oil and gas leases and one active lode claim mapped within 1 km of 14 distinct lots. Eight lots had direct polygon overlap. Claim MT101484310 mapped over lot `25069419101010000` and 810.39 m from `25069430101010000`. Survey-level maps can overstate the land occupied. Confirm rights, surface use and the exact instrument with the relevant agency. No active geothermal record was found in the search.

For each lot the dated source entries link to the specific BLM MLRS oil and gas, geothermal and non-closed mining layers. Geometry distances use a local azimuthal equidistant projection centered on the lot. A 1,010 m query envelope precedes the exact 1,000 m distance test. Positive intersection area distinguishes direct overlap from nearby activity. Only Active and Authorized count toward the activity warning. Lease year is the effective year. The mining service lacks that field.

The BLM mineral map gave a positive share on 83 lots, including 30 below 0.01%. Check small overlaps for boundary misalignment. Union federal polygons before measuring share in EPSG:5070. Montana and Oregon/Washington use public or acquired mineral codes. Utah uses checked mineral categories. Restricted, other and unknown codes remain unresolved. I found no statewide layer in the Idaho or Nevada BLM service catalogs, so 25 lots have unknown coverage. No overlap cannot prove private minerals.

The state checks use Montana DNRC active oil and gas leases, Idaho Land Use Activities mineral leases and Utah SITLA energy and mineral contracts. No qualifying record was found within the search radius. Montana coverage excludes other commodities. State leases outside these three states are unknown. The per-lot warning prioritizes active federal activity, then possible split estate on mapped federal interests, then unknown. No active or historic record establishes present title by itself.

## Replay and disk

Run `python scripts/snowrecon_subsurface.py /path/to/empty-scratch` after the sale-title and GLO builders. This uses dated manual GLO observations and live public GIS. Tests use committed records offline. Checked the lidar claims inventory before starting. No lidar claims, DEM reads or terrain work were needed.

The run started with 7,162,792 KiB free and had 6,611,864 KiB free after publishing. Scratch measured 6,712 KiB including the GIS cache. The GIS response meter recorded 3,923,375 bytes. The two GLO searches used the public portal separately.
