# Idaho, Washington and Nevada lidar audit

This diagnostic tests the private 15–25° return and other terrain gates at a finer resolution. Plot Swipe displays the result on the measured layout only. Published R0 tiers, floors, road distances, votes and pins are unchanged.

## Results

None of the 32 measurable sites retained a 150 m intermediate return or came within 5 m. This includes 30 published passes and two discretion layouts. The longest return was 141.1273193359375 m on Idaho parcel `43N07E020200`. Two Idaho sites also exceeded the steep-run limit and one missed capacity. Seven more windows needed non-COG tiles and one lacked complete coverage.

| State | Checked | Confirmed | Weakened | Failed on lidar | No usable lidar | Deferred |
|---|---:|---:|---:|---:|---:|---:|
| Idaho | 29 | 0 | 0 | 27 | 2 | 34 |
| Washington | 11 | 0 | 0 | 5 | 6 | 3 |
| Nevada | 0 | 0 | 0 | 0 | 0 | 3 |

The meter recorded 850,063,861 bytes, including preliminary probes and a repeat read for the #291 regression. The main run started with 4.67 GiB free and observed a minimum of 4.18 GiB. The regression matched the return, cat and tracked polylines, longest steep run, relief, above-floor vertical and ski acreage for `PNW-53033-0126089001`.

## Scope

The [plan](snowrecon_us_lidar_audit_idwanv.plan.json) lists the published pass and discretion inventories separately, then combines layouts connected by shared parcels within each state. A discretion assembly can connect two pass groups. The representative with the fewest parcels comes first. For equal counts, Washington precedes Idaho among the single lots, then discretion precedes pass within each state, then IDs sort lexically. This gives both states and both tiers coverage before the 40-site cap. The ranking is a diagnostic on those layouts alone.

All three Nevada sites need two lots and remain in the queue. The two Sierra floors were independently replayed using the cached observations, McCall calibration and the Carson builder's station selection. The plan records both fits. This does not check Nevada terrain.

## Measurement

- Use the USGS National Map 1 m inventory and read only windows from verified COGs through GDAL `/vsicurl/`. The loopback gateway meters TNM payloads and S3 byte ranges. The report includes preliminary and repeat reads in the total. No whole tiles are stored.
- Read the projected site extent plus 500 m. Use the catalog order, filling uncovered cells from subsequent tiles. Require complete data across the parcel analysis rectangle plus a five-cell halo. Stop on a needed non-COG or incomplete coverage and retain the published baseline.
- Follow [#291](https://github.com/Horizon88/land-app/pull/291) on a 3 m UTM grid from 1 m sources. The bilinear resampling here is local. The regression runs both analyses on the same input window, isolating route logic from differences in raster services.
- Recompute relief, vertical above the published floor, maximum continuous steep run and the steep fraction inside and outside the rasterized return. Find the longest qualifying vertical on the private D8 graph. From its base, test the route to the private high point at 25° for the cat and 15° for the tracked vehicle. Road distance is the original parcel proximity screen, which establishes no winter access.
- Capacity uses only above-floor ski acres reachable from the return base on that 25° graph. Use shared R0 thresholds at full precision. A single eligible miss of at most 5 m is `weakened`. Any larger miss fails. The [report](snowrecon_us_lidar_audit_idwanv.json) includes signed margins, deltas against published values, polylines and a ranking by return margin. A negative margin is a shortfall.

Run `python scripts/snowrecon_lidar_idwanv.py` with the pinned #291 commit in local git and the Carson weather cache populated. The Sierra check reads local files only. Offline checks use `python -m pytest tests/test_snowrecon_lidar_idwanv.py` and `node tests/lidar_idwanv_browser.cjs`.
