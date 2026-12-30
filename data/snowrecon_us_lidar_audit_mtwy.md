# Montana and Wyoming lidar audit

All 37 checks finished. The published R0 pass list may overstate the number of viable returns. The comparison changes both terrain resolution and route method, so it cannot isolate the effect of resolution. This audit leaves all published decisions unchanged.

| Published group | Confirmed | Discretion only | Fails on lidar | No usable lidar |
|---|---:|---:|---:|---:|
| R0 pass | 11 | 2 | 12 | 2 |
| R0 discretion | 0 | 0 | 3 | 2 |
| R2 shadow comparison | 5 | 0 | 0 | 0 |

All 15 failures missed the 150 m intermediate return. Two also missed capacity. The two R0 passes within discretion measured 148.636474609375 m (1.363525390625 m short, W2-MT-06025613101010000) and 149.884033203125 m (0.115966796875 m short, ASM-MT-302289B37FFCA2B2). The Lincoln WY pass missed by 6.972412109375 m.

All five R2 shadow sites retained a modeled private cat connection to a mapped road. On the same Broadwater window at parcel 43159405101010000, #291 and this audit matched on return, vertical, steep run, steep share and both vehicle paths. The 155.915771484375 m return uses staged COG windows. The earlier #291 publication used a different USGS mosaic.

Four sites retain the 10 m screen. One source was non-COG, two had incomplete coverage and one had no TNM product. The initial USGS disconnect resolved on resume. No site exhausted retries.

## Evidence

The JSON groups published rows sharing a parcel separately within each outcome and rule. It uses the fewest lots, then the longest published return and then plot ID. Only the exact representative gets a card line. The sample includes 26 MT and one WY R0 pass groups, three MT and two WY discretion groups and five additional R2 comparisons. Shared land between scenarios is possible.

The builder reads TNM metadata and staged USGS 1 m rasters inside a 500 m buffer. It checks COG layout, then reads pixel windows through GDAL /vsicurl/ with a loopback byte meter. In overlaps the first valid pixel wins in reverse URL order. Window coordinates are pixel offsets and dimensions. Bounds are metres in the indicated UTM CRS. The meter counts payload bytes, reserving the full requested range even on failure. The first run included a 16 KiB header probe. No raster files are retained.

As in #291, bilinear resampling places elevations on a 3 m grid. The audit uses the original fitted floor, published road distance, D8 parcel-contained return and ascent routines, and sustained steep-run test. Capacity uses terrain reachable from the modeled base at cat grades up to 25°. On-return share counts parcel cells touched by the line. The road check for R2 tests a path to a cell crossed by an in-parcel TIGER 2025 road. It cannot verify legal or winter access.

## Run and safeguards

The initial disk check recorded 5.23 GiB free. The 4 GiB guard paused the run during shared disk pressure. Resuming kept all prior byte reservations. Total reserved payload was 785,211,950 bytes out of 1 GiB. Failed range attempts are charged before the next request. Requests retry after 1, 2 and 4 seconds. A fourth host failure records `no_lidar` with reason `host failed` and retains the baseline. A guard or budget stop leaves a pending site.

Run `python scripts/snowrecon_lidar_audit_mtwy.py` with the cached TIGER roads and county boundaries. It imports the merged #291 routines directly and restores the published meter and completed records when scratch has been cleared. A completed audit needs no network requests. The JSON stores the full measurements. Plot Swipe loads a compact card subset by exact plot ID.
