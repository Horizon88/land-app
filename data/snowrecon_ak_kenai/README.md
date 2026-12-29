# Kenai Peninsula Borough, AK-2

No qualifying sites in this search. All 3,742 route tests missed 150 m of continuous intermediate return. Every return in the 5 m discretion band also failed sustained steepness. The longest return on terrain that cleared steepness measured 105.29791933081276 m.

## Reproduction

Use a fresh, empty KENAI_WORK directory on a volume with at least 5 GiB free plus scratch. The builder checks the free-space floor and limits scratch to 1.5 GiB. Run each stage from the repository root with the SnowRecon Python dependencies.

1. Run `python scripts/snowrecon_ak_kenai.py mask`. Publish cells.json before parcel acquisition. The original mask was pushed at 4fc27fef6c96b0d28b6e3420a23a74141ade3236.
2. Run `python scripts/snowrecon_ak_kenai.py acquire` for the allow-listed KPB and BLM queries and the fine terrain. Use a new scratch directory for a new run because intermediate pages belong to a single source snapshot.
3. Run `python scripts/snowrecon_ak_kenai.py plan` to generate assembly jobs.
4. Run `python scripts/snowrecon_ak_kenai.py publish` to use the saved AK-0 snapshot. To refresh the snapshot, append the path to data/snowrecon_us_ak_snowfit.json from AK-0. The source here is 0f4188c5a9c78eee1050c108dfeec50c9fb42c26. Its SHA-256 is in r0.json. Southcentral did not validate. Only eligible SNTL stations within 60 km of each centroid enter the diagnostic R0 fit.
5. Run `python -m pytest tests/test_snowrecon_ak_kenai.py tests/test_snowrecon_us_gates.py`. Run `node tests/ak_kenai_browser.cjs` with the AK-1 docs directory as its argument until the Alaska loader lands. The test isolates Kenai in the loader manifest, then tests voting and pins separately on existing cards. Remove the dedicated scratch directory after verification.

## Coverage and limitations

- The road screen uses Census TIGER 2025 lines, including local and vehicle trails. It gives no assurance of winter or legal access. The USGS seamless 1 arc-second DEM is sampled at 25 m in EPSG:3338. Local relief uses road-near pixels in an 81 × 81 window. The query coalesces 25 m pixels to 100 m for transport and refines intersections locally. The 145 m screening band preserves discretion.
- KPB counts cover the entire layer. Spatial results cover only the mask. Native allotments are excluded. Any positive-area BLM allotment, public or undetermined overlap removes a candidate. This conservative rule may discard viable parcels where boundaries disagree. The Native corporation flag comes from either source. Every group requires at least one otherwise eligible private member. Multipart or ambiguous parcels are skipped.
- Fine terrain uses 5 m IfSAR bare earth resampled to 10 m. Two blocks missing from the ImageServer catalog use a direct USGS DTM. Seven tiny polygons had no grid centre. No remaining parcel had a terrain gap. Public contact measures perimeter within 10 m of Chugach USFS units, for information only.
- The search grows groups along shared edges of at least 20 m. High-point growth stops at five parcels. Return-directed growth starts at singles and adjacent pairs and stops at eight. These are selected paths through the graph, not exhaustive combinations. Native-only groups and groups below 145 m of gross relief are discarded before routing. Counts include overlapping alternatives. The pass-site count merges shared parcel IDs.
- Evidence records exact measurements and the first binding gate separately from the full gate flags. The empty shard belongs to the shared AK-1 Alaska manifest under the key `kenai`. This lane does not change the app, its routing or existing cards.
