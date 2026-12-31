# Run 151 replay and reading guide

The preregistration is in commit 9dcf54ac. The branch published the ordered census at b5839d78 before native work. The final census adds freshness dependencies and exact boundary and snow margins. It preserves the queue. B71 lane 4 is pinned at 0beb1cbc. Fetch that history for the cross-branch audit and full rebuild. The ordinary CI check uses only tracked files.

## Scope and interpretation

The archive index gives a code in each URL, size and digest. It has no name field. The survey joins the code to N03, including Sapporo wards. The N03 intersection uses WGS84 geodesic circles sampled at 0.1° bearings. Lot membership uses the direct geodesic distance of each whole-lot centroid. Cell area is the clipped land intersection in UTM 54N. Counts by town include shared cells while the headline counts each mesh once. A town without cached data or under the prefectural hold is untested.

Pool counts reconcile whole lots to outside band, outside passing meshes, prior exclusions, coverage below half and the screened set. The public census includes per-lot stage stops, exact areas, 5 m edge cases and forest overlaps that need boundary review. A public-land sliver is held for review under the strict private-land definition. It is never treated as cleared. Occupied lots and operating areas cannot enter the graph. Unmeasured layers on stopped lots are unknown. A09 and A29 are warnings. No name-based grouping is inferred.

The coarse lattice and lift diagnostics order work only. The only early block cuts are area and the maximum component diagonal in the inset. Coarse views outside the pinned sightline raster remain unknown. The tier is the strongest member tier, and the distance band uses the nearest member. The directed coarse path uses 15–25° steps. Run 140 and the sixteen CR-B grids govern the actual test. A void outside a tested route does not invalidate the measured line, but other possible lines remain unresolved. The six plotted shapes are search footprints, never proposed acquisitions. No passing line triggered a cover, road, cat route, runout or title plan.

The historical table is a separate read-only comparison. A binding label alone does not prove the remaining gates passed. Only joint measurements are admitted. No live snow substitution or vertical discretion is counted as a normal pass. The table uses exact selected station results and the source's applicable G02-12 v1 threshold. A missing view or unrecorded lift dimension is unknown. For B71.1 records without published travel, the pinned access builder uses the recorded lift base. Duplicate parcel sets retain the additional source and margin. Prior reviews are context and do not enter the new search universe.

## Reproduction

Run with the existing SnowRecon geospatial environment, openpyxl, cached verified archives, the Run 145 elevation and land caches, the Run 150 controls and local access snapshots. No cadastral network fallback is permitted. Keep scratch private and separate from shared tiles.

```sh
export PYTHONPATH=scripts
python scripts/check_snowrecon_r151.py --lane4 0beb1cbc
python -m pytest -q tests/test_snowrecon_r151.py tests/test_snowrecon_sweetgrass.py tests/test_snowrecon_r148.py
node tests/test_snowrecon_r151.cjs
```

For native regeneration, use a private empty SNOWRECON_SCRATCH directory and verify the 5 GiB reserve first. Run these stages sequentially. The scope file is already frozen. The cells and bounds stages use cached GSI 14 tiles or acquire missing ones. The native fetch is limited to the published footprint list. Keep the two-worker limit across stages.

```sh
for stage in controls cells land screen blocks bounds census; do
  python "scripts/snowrecon_r151_${stage}.py" || exit 1
done
python scripts/snowrecon_r151_native.py fetch
python scripts/snowrecon_r151_native.py survey
python -c 'from snowrecon_r151_native import traces; traces()'
python scripts/snowrecon_r151_native.py replay
python scripts/snowrecon_r151_report.py
```

Check the privacy digest and all input pins before publication. Remove only the private scratch after replay.
