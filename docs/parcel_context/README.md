# Plot Swipe parcel context

The map uses ordinary relative GETs. Deploy this folder beside snowrecon_map.js, including the binary files. Serve .bin as ordinary bytes without a Content-Encoding header for the stored gzip payload. No range service is needed. The existing outlines remain available if loading fails.

The US inventory comes from the Swipe catalog, including rejected rows, assembly variants and Bitterroot. Windows extend about 3.2 km beyond all four sides of the polygon envelope. Where a verified edge is missing we used a larger search around the listing and explicitly excluded it from the edge guarantee. Coverage means a complete search window against the available map, not that every area has surveyed lots. Public land, water and gaps in original mapping may have few lines. Each coverage.json record gives the old minimum extent in metres where measurable (negative if short of a plot side), west/south/east/north plot and query bounds, source keys, missing jurisdictions, intersecting ring count and any card note. Old extent is a linework bounding-box measurement, not an assumed clip distance.

US keys are state FIPS and optional county, or ID for Idaho county supplements. Sources are MT DNRC, Public Idaho Parcels and county layers, Wyoming Parcels for 2026, Nevada Division of Water Resources, California Statewide Parcels, Washington Current Parcels (including the cached Stevens Pass window), Utah SGID and the Oregon and Colorado county layers used by the deck generators. Use the cached TIGER 2025 county polygons for intersecting jurisdictions. Query unfiltered intersecting geometries in EPSG 4326 with pagination, no owner fields. Filtered candidate caches cannot stand in for a complete window.

## Packing and checks

Run `python scripts/build_parcel_context.py us PRIVATE_DIR STAGING_DIR` against private extracts. The plots JSON object is keyed by viewer ID with tabs, country, plot bounds, box (search bounds), old (old line bounds or null), missing (no plot polygon). The jobs and extra JSON objects map unique file stems to [source key, query bounds, plot IDs]. Extra contains optional ID county supplements. Each stem.gz is a gzip JSON array of GeoJSON geometries only. A missing primary file marks the affected windows incomplete. Use a fresh staging directory and inspect the report before replacing a region.

The packer retains intersecting polygons whole and rounds on one shared microdegree grid. Each ring occurs in one spatial batch, indexed by its full extent. The gzip payload contains little-endian signed 32-bit integers, ring count, vertex counts, then longitude/latitude pairs in microdegrees, delta coded within each ring. No attribute section. Filenames use the first 16 SHA-256 hex digits.

Run `python scripts/check_parcel_context.py` and `node scripts/check_parcel_context.cjs us`. The latter uses Playwright with Chrome. Phone screenshots are in scripts/parcel_examples. Set PHOTOS to an output directory and ONLY to a deck for live satellite imagery. BEFORE selects an older map script.

## Japan

Run the packer with `jp` and check the browser with `node scripts/check_parcel_context.cjs jp`. The inventory includes every populated Japan region, including review, decision and discretion rows. Shared IDs are counted once per deck in the report and once overall.

Hokkaido uses cached Ministry of Justice 2026 registry map XML with public coordinate systems. Five-digit keys correspond to N03 municipality codes. Missing or unreadable archives use the [April 2024 AMX fude map](https://data.source.coop/smartmaps/amx-2024-04/MojMap_amx_2024.pmtiles) already used by the viewer. The Honshu lifecycle cards use that edition across their full windows to match the original map source. Editions can differ at municipal borders. These public maps do not establish surveyed boundaries or ownership.

For the private packer inputs, jpjobs maps municipality codes or Honshu to the IDs whose search windows intersect them. Use jpCODE.gz for XML geometry and amCODE.gz for AMX. Select complete polygons before packing. For AMX, read z14 tiles in integer grid coordinates, group by source feature ID and prefer a full copy inside the buffered tile. For a fragment touching the 80-unit clip limit, follow the ID into the adjacent tile on each affected side until all continuations are available. Union overlapping copies of the same feature before conversion back to longitude and latitude. Omit unresolved fragments and list their affected IDs by code in partial.json. The shipped batches do not require PMTiles or range requests.
