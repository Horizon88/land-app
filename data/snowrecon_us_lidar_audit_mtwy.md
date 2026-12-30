# Montana and Wyoming lidar audit · partial results

The USGS host `prd-tnm.s3.amazonaws.com` closed the connection while reading MT Statewide Phase 5 tile x48y514. Reads stopped. Of 37 checks, five have 1 m measurements, one Sublette site retains its 10 m evidence because its source lacked COG layout, and 31 remain pending. Pending includes the five R2 road checks. The measured subset cannot establish a regional survival rate.

Two of the five Montana R0 sites still clear the diagnostic screen. Three fall short on the intermediate return. The shortest miss is 5.643798828125 m, outside discretion. No published decision changed. The difference includes both terrain resolution and the route method.

## Evidence

The JSON groups published rows sharing a parcel separately within each outcome and rule. It uses the fewest lots, then the longest published return and then plot ID. Only the exact representative gets a card line. The sample includes 26 MT and one WY R0 pass groups, three MT and two WY discretion groups and five additional R2 comparisons. Shared land between scenarios is possible.

The builder reads TNM metadata and staged USGS 1 m rasters inside a 500 m buffer. It checks COG layout, then reads pixel windows through GDAL /vsicurl/ with a loopback byte meter. In overlaps the first valid pixel wins in reverse URL order. Window coordinates are pixel offsets and dimensions. Bounds are metres in the indicated UTM CRS. The meter counts payload bytes, reserving the full requested range even on failure. The first run included a 16 KiB header probe. No raster files are retained.

As in #291, bilinear resampling places elevations on a 3 m grid. The audit uses the original fitted floor, published road distance, D8 parcel-contained return and ascent routines, and sustained steep-run test. Capacity uses terrain reachable from the modeled base at cat grades up to 25°. On-return share counts parcel cells touched by the line. The road check for R2 tests a path to a cell crossed by an in-parcel TIGER 2025 road. It cannot verify legal or winter access.

## Resume after authorization

Use the #291 commit in the report. The builder checks the module hash. From a checkout with that commit available and at least 5 GiB free, stage the import outside the repository.

```sh
mkdir -p /tmp/sr210a
git show 29a51be8b564b5f542be8024236e698ab375f2a8:scripts/snowrecon_r2_route_detail.py > /tmp/sr210a/snowrecon_r2_route_detail.py
PYTHONPATH=/tmp/sr210a:scripts python -m snowrecon_lidar_audit_mtwy
```

The builder restores completed records and the cumulative meter from the JSON. It resumes one site at a time, stops on a range failure, and compares the first shared Broadwater window directly with #291 when reached. Keep the report and card file together.
