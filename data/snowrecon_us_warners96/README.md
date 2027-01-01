# Oregon Cascades and the California Warners

1 January 2027 · [Phone cards](../../docs/snowrecon_us/warners96/index.html) · [Oregon evidence](layouts.json) · [Controls](controls.json) · [California coverage](coverage.json) · [Window counts](windows.json)

## Oregon

All 22 remaining layouts from [#647](https://github.com/Horizon88/land-app/pull/647) stay `pending_lidar_final`. There are no new terrain scores, candidates or handoffs. The 15 previously measured layouts keep their results. The Jackson operating-terrain exclusion remains last.

| County | Layouts | USGS 1 m | DOGAMI project sampled | Control blocks checked | Decision |
|---|---:|---|---|---:|---|
| Lane | 3 | No product in #647 | Southeast 2023, North Crater–Crescent Lakes | 7 | Two controls passed. Cells missing inside the buffered footprints |
| Linn | 2 | No product in #647 | Sweet Home 2016 | 1 | Incomplete native control |
| Clackamas | 1 | No product in #647 | Wasco 2015 | 12 | No complete pair |
| Hood River | 16 | No valid cells | Eagle Creek 2022 | 4 | No complete pair |

The six without products came first. The other 16 tied at 224.202432118429 m in the earlier ranking. The native Hood River TIFF passed the array, CRS, transform and nodata identity check. It contributed none of the 58,359,419 required cell visits across overlapping layouts. The ledger gives each denominator separately.

The Oregon ImageServer catalog returns overlapping extents. We used visibility at a representative point in each lot to select the project to check. That sample cannot establish uniform provenance across a whole layout. We searched TNM within the county group bounds expanded by 0.25° on each side, checked DOGAMI visibility at the returned tile centers and read the central 512 × 512 native blocks for matching projects. These are bounded control attempts. Other controls may exist. Of 24 blocks, 20 lacked complete native coverage. Two more returned DOGAMI NoData at the center. Zero-filled exports at those locations cannot serve as measurements.

The two independent Southeast controls used the same lower datum within each pair and the #446 comparison on a common 3 m analysis grid. DOGAMI minus USGS differences in metres were as follows.

| Native block | Vertical | 15–25° return | Longest steep run, both sources |
|---|---:|---:|---:|
| x57y482 | −0.0250244140625 | +0.0009765625 | 22.242640687119284 |
| x57y483 | −0.0047607421875 | −0.008544921875 | 0 |

The 3 ft bare-earth TIFF has untagged zeros along a seam high on the mountain. Nearest-neighbour sampling on the 1 m UTM grid preserves the voids. On a second check of the first, middle and last affected cells, Identify returned NoData at two centers and a height at the edge. The exported raster governs coverage. We counted 3,505 / 2,593,595 missing on the single lot, 7,113 / 4,535,022 on the pair and 7,113 / 5,023,646 on the triple, including the 5 m buffer. No interpolation across gaps or use of statewide controls from other projects.

The [earlier adjacency ledger](../snowrecon_us_absaroka93/parcels.json) supplies the original blocks, per-lot boundary figures and mapped operating distances. We refreshed 13 lots, reproduced every clipped footprint fit and verified common records and matching mailing fields in memory on all 18 combinations. Matching mail alone cannot establish ownership. [IRS](irs.json) exact matches and [operating areas](operating.json) are screening evidence only. OpenSkiMap lists Warner Canyon as operating. No layout has official resort clearance. Deed restrictions, easements, winter access and sale status remain unknown.

## California

We used the public statewide parcel view filtered by county, repaired 33 Modoc and 41 Lassen geometries and removed PAD-US 4.0 nonprivate fee and trust land, BLM surface management and Census tribal polygons. The residual is a search mask. See coverage.json for source URLs, hashes and gaps. Both counties returned all records. The union leaves 30,294,779.890179634 m² uncovered in Modoc and 428,743.61745738983 m² in Lassen.

All 202 EPSG:5070 windows intersecting either county were screened, including the entire Warner range in both counties. Keys are 12 km grid indices. Alongside the 60 km center count, a 70 km search includes the half diagonal plus projection allowance. It bounds the number of eligible GHCN SNOTEL stations available anywhere in each window.

| Upper count | 0 | 1 | 2 | 3 | 4 | ≥5 |
|---|---:|---:|---:|---:|---:|---:|
| Windows | 149 | 15 | 11 | 21 | 6 | 0 |

The station rule stopped the run before S2-P. No corridors, blocks or lidar measurements were attempted in California. All nine earlier Modoc sets, including eight ranked sites, are cited with travel distances in [summary.json](../../docs/snowrecon_us/warners96/summary.json). None were remeasured.

- Steens — no_R0_floor (2 stations, #587/#623), not run
- Alaska — closed for lack of 1 m coverage (Kenai 0 hits) and blocked AWDB, not run
- Absaroka — ownership_unverified (manual list)
- Carbon — manual recorded-instrument item

## Replay

Use the SnowRecon GIS environment and existing public caches. Run the following stages in order with a fresh scratch directory. Live upstream results may change. Review the date and recheck counts before publishing a new snapshot.

```sh
export PYTHONPATH=scripts:data/gate76d
mkdir -p /tmp/sr96a
python data/s2p90/calibrate90.py >/tmp/sr96a/cal
python scripts/snowrecon_warners96.py refresh oregon_mask geos projects native
python scripts/snowrecon_warners96.py identify downloads references probes windows compare coverage audit seams
python scripts/snowrecon_warners96.py parcels ca_sma unions triage publish
python -m pytest -q tests/test_warners96.py tests/test_absaroka93.py data/s2p90/test_private.py
node tests/warners96_browser.cjs
```

[disk.json](disk.json) logs 359,485,378 bytes in total and a minimum pre-request free space of 7,919,706,112 bytes. No disk pause occurred. No personal fields, raw parcel downloads or lidar tiles are part of this publication.
