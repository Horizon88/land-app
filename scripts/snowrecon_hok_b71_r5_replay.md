# Rusutsu evidence replay

Run `python3 scripts/check_snowrecon_hok_b71_r5.py` offline from the repository root.
The original scope commit predates reassignment of the 2,024 deferred blocks.
The check expands those group indices from the frozen lane 4 census and adds
all their lot hashes to the Run 150 and 151 exclusions. There is no backup sweep.

## Measurement order

Use a dedicated SNOWRECON_SCRATCH and the lane 4 native environment. All
OSM, institutional, cadastral and raster inputs must stay in private storage.
The changing Geofabrik download must match the pinned hokkaido.osm.pbf.
The official snapshots are indexed by source name in the dossier. A later
snapshot may change and cannot stand in for a missing historical response.

1. In snowrecon_hok_b71_r5, run extract(), resort(), initial(), control5(),
   subsets(), roads5(), choose(), routes5() and coverage(). The nine cover
   votes replay natively. For the ten old misses, recompute percentiles from
   the archived direct drops. Do not infer missing geometry from the results.
2. Run resort(read(T / "routed")[:3], "check10") for the smaller footprints.
   Run the snow and A4 scripts for the Sentinel and runout measurements.
   The source script records public pages in the private cache. Only publish
   metadata and reviewed conclusions. Stop on access restrictions.
3. In snowrecon_hok_b71_r5_land, run restore(), layers5(), historic(), view5()
   and parcels5(). The last step writes a private, ignored lookup worksheet.
   The site comes from the original verified polygons. For every parent
   containing that subset, a possible neighbour must be either a member or
   within 5 m of the parent. Intersect these lists and retest available
   polygons. Keep unresolved contacts at parent scale. No missing polygon
   is classified as clear. The access estimates include only identified
   records. The April 2024 geometry is independent historical evidence.
4. Run the report script to stamp both products. Review every output for
   private data before updating the separate privacy checksum.

Road survey distances use projected base-to-line distance. The proof expands
the tile search until the nearest missing tile edge minus a 2 m guard lies
beyond the measured public road. The road ledger keys use z/x/y/feature index
or an OSM way ID. Evidence lists refer to the dossier source keys. Unknown
means that the public material did not locate a matching designation.
Travel estimates and avalanche screens are desktop diagnostics only.
