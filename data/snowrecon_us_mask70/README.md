# Nevada and Southcentral Alaska · 31 December 2026

No lead or new claim. The six Nevada combinations never reach their own snow floors. Of 1,281 Kenai options, 1,279 fall short on relief. The two high parcels each have two adjoining non-private lots. Neither has a plausible 150 m return on the screening grid. The USGS 1 m product query returned zero items for both. Alaska remains AK-0 unverified. No state substitution, IFSAR confirmation or terrain promotion.

## Reading the evidence

* NV.json and AK.json give every 2 km node, station set and local fit. The station dictionary maps SNTL identifiers to GHCN USS IDs. Only a 60 km fit with n ≥ 6, r² ≥ 0.4 and a numeric floor qualifies. The two Toiyabe windows yield no qualifying nodes. mask.geojson contains qualifying squares clipped to the original windows. Alaska uses the nine original 25 km AK-0b cells in ak0b.geojson as the outer limit.
* The final ledgers count each intersecting ID once. Service envelopes are broad-phase queries. Only fully contained parcels enter terrain screening. Mask-edge lots retain outside area. Prior IDs are cited first, including 120 Nevada records. Mat-Su and Anchorage have no intersections. Santa Rosa's one contained lot is 2149.0798107154897 m from a qualifying public edge.
* Nevada uses state geometry following the Elko 403 documented in snowrecon_lot_flags.py. The geometry is compared to PAD-US 4 fee and BLM surface management. Kenai uses borough private class and Alaska BLM surface management. Unknown and non-private land cannot qualify. Public contact requires a USFS or BLM gap ≤ 5 m on each source. Public strips must fit the 5 m boundary band and width limit per lot and are cut before sampling. Independence 5120016 and 5130012 exceed the limit on SMA. Surrounding lots without their own edge can contribute to a connected option.
* The owner-block builder keeps every edge seed and connected subset through five lots. Kenai uses anonymous indices from normalized public records. The 157 single or common-block options have priority. 1,123 mixed options and one unknown are retained as comparisons. Elko owner unavailable throughout. Neither block numbers nor a road intersection imply rights.
* Triage rows use the clipped union centroid (longitude, latitude) for an independent R0 fit. Relief equals the highest sampled cell minus the higher of the lowest cell or floor, bounded below by zero. Return span is the greatest elevation range in an eight-connected component of 15–25° cells above the floor. This is a screening proxy only. No option met both 150 m tests, so there is no shortlist for high-corner routing, capacity or 1 m measurement. Steep share alone excludes nothing. The road gap uses 2025 TIGER roads. Getting-there distances use the shared access builder.
* Rule 10 remains unresolved throughout. OpenSkiMap operating polygons from the cached ski_areas extract can flag a conflict. Neither polygon separation nor a negative IRS EO comparison clears ownership, subsidiaries or zoning. The Nevada extract selected 230 organizations but no Elko owner tuple is available. Alaska selected 142, with 240 comparisons and one missing record. Rule 7 remains unknown. No registry requests.
* run.json records the service URLs, cumulative response bytes and free space before requests and after processing. The two Alaska 502/504 tile gaps were filled using constrained exports on the same 10 m grid. No shared tiles were removed.

## Replay

Use the existing SnowRecon environment with the GHCN, PAD-US, OpenSkiMap, TIGER and access caches. From the repository root, start with a fresh lane scratch directory. The offline tests only require the station cache.

```sh
export PYTHONPATH=scripts:data/snowrecon_us_mask70:data/snowrecon_us_ak64:data/snowrecon_us_sweetgrass_rule10:data/snowrecon_us_mt_cadastral
export SG_WORK=.west/mask70
python -m mask70
python -m acquire70
python -m screen70
python -m surface70
python -c 'from surface70 import verify_land; verify_land("AK"); verify_land("NV")'
python -m blocks70
python -c 'from blocks70 import fill,crop_missing; fill(); crop_missing((3338,245000,1175000)); crop_missing((3338,255000,1155000))'
python -m owners70
python -m triage70
python -m check70
python -m lidar70
python -m finish70
python -m pytest -q data/snowrecon_us_mask70/test_mask70.py data/snowrecon_us_ak64/test_ak64.py tests/test_owner_blocks.py
node tests/mask70_browser.cjs
node tests/follow68_controls.cjs
node --test tests/test_snowrecon_lands.cjs tests/test_snowrecon_land_status.js tests/test_rule10_us34.js
```
