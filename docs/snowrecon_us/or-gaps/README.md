# Douglas County high ground and separate Pacific Northwest evidence

Open `#snowrecon-or-gaps` for the six-cell R0 coverage report. The original county catalog required an access check. The county's separate public DouglasCountyORData parcel layer responded to a count probe and field review. The scanner requests only TAXID, MTLACREAGE and PROPCLASS plus geometry. It retains none of the raw feature responses here.

The R0 masks reproduce the 13,026 previously uncovered Douglas pixels. Of 335 hits, 323 were repeats including duplicate geometries within a single layer. Of 12 distinct taxlots, seven were multipart and the five remaining polygons failed the public land exclusion. A separate vector check confirmed non-private fee overlap for all 12. No candidates reached routing. Window counts assign a repeated parcel to its first cell.

## Evidence method

Only `shadow.json` contains diagnostic outcomes. Neither the status page nor its plot index reads that file. The R0 rules and all existing decks are unchanged.

- Every in-state grid center missing a qualified R0 fit gets all three station fits. Each qualifying diagnostic rung uses the same 150 m high-ground threshold. The scanner queries the union of their masks once, then compares both rungs on the same candidate population using fresh centroid fits. A qualified center does not guarantee a qualified parcel. Raw extrapolations, even implausibly high ones, remain visible without capping.
- The Eastern Oregon replay uses the committed evidence ledger and the original 20 m county grid. The builder verifies exact relief before recomputing skiable acreage, supported vertical and capacity on parcels with a fitted line. Road, steepness, return and transport come from the original measurements.
- The new sweep uses 3DEP on a 10 m projected grid. It screens non-private PAD-US 4.0 fee areas, TIGER AIANNH, prior decks, roads and relief before routing singles and adjoining groups of up to three. The raster boundary allowance is followed by exact polygon exclusions. A distinct site is a connected group of passing alternatives sharing county-qualified parcel IDs. Rungs are alternatives and must not be summed.
- For R1 the eastern ranges use the configured crests. Elsewhere the Pacific Crest Trail is a proxy for the Cascades divide. The local line uses median longitudes within 0.1° of each latitude at 0.2° steps from 41.6 to 49.0, from [PCTA Centerline](https://services5.arcgis.com/ZldHa25efPFpMmfB/arcgis/rest/services/PCTA_Centerline/FeatureServer/0) in geographic coordinates with 0.002° simplification. This proxy is approximate, especially outside the Cascades. It has no effect on R0 or R2.
- Range names denote search groups. The Elkhorns group includes the ledger's Baker foothill plots. Steens is the southern Harney search through 43.11° N. The Warners group covers Lake County. Central Washington groups Kittitas and Chelan. Malheur cell 147 has 44,834 candidate pixels outside the available adapters. The public catalog entry for that county returned an invalid service URL. No parcels are inferred there.

## Reproduction

Start in the repository root with the SnowRecon Python environment. Use the pinned adapter and grid from PR #219 while it is separate from main. The script verifies all three file digests before importing the adapter.

```sh
git fetch origin refs/pull/219/head
pin=94c27e9802d42d868a7e3764118bc8c48f5c0feb
inputs=$(mktemp -d)
git archive "$pin" scripts/snowrecon_pnw_sweep.py docs/snowrecon_us/pnw-sweep/index.json docs/snowrecon_us/pnw-sweep/fits.json | tar -x -C "$inputs"
python scripts/snowrecon_or_gaps.py --pnw-root "$inputs"
python -m pytest -q tests/test_snowrecon_or_gaps.py
```

The initial disk check reported 9.7 GiB free. The grid stage logged 8,376,225,792 free bytes. The run cache under `~/.cache/snowrecon/us/or-gaps` holds packed masks, field-limited queries and routing checkpoints. Use an empty run cache for a new source vintage. The guard stops below 5 GiB free or at 2 GiB of run scratch. Source tiles are reused or streamed with byte ranges. No intermediate raster is written to disk.
