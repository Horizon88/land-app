# Absaroka recovery and Oregon Cascade private returns

[Phone review](../../docs/snowrecon_us/absaroka93/index.html) · [Absaroka evidence](recovery.json) · [Oregon coverage](coverage.json) · [Parcel and neighbour checks](parcels.json) · [Layout outcomes](layouts.json)

## Absaroka

The Park County parcel 16490302813000 keeps its original #638 result. The statewide Wyoming parcel service returned both adjoining records again. Neither supplied an ownership name for comparison, so additions remain **ownership_unverified**. There is no eligible same-owner extension, and no new candidate or outreach packet.

| Layout or adjoining parcel | Shared edge | Own floor | Return | Cat route | Capacity |
|---|---:|---:|---:|---|---|
| 16490302813000 | — | 2689.497105329379 m | 196.306396484375 m | No qualifying uphill route | 2.262023618648737 days |
| 99000100000005 | 400.74462518273685 m | Unverified addition | — | — | — |
| 99000100000003 | 7027.340126130793 m | Unverified addition | — | — | — |

The only admissible footprint is identical to #638. Its verified USGS native grid has no missing required cells. It offers 366.3297989674961 m above the floor, a clear return and a 0 m road gap. Uphill transport fails and capacity misses three days by 0.7379763813512632 days. Neither gate receives vertical discretion. The public fee intersections in the evidence cover only the first 50 m alongside the anchor. They cannot establish title.

Carbon remains in the manual batch for the recorded easement instrument. Public access is closed under the 1998 easement. The single-lot preference is unchanged.

## Oregon

| Group | Previous checks in v20.74, v20.76 and v20.83 | Private endpoints | Checked |
|---|---:|---:|---:|
| North | 0 / 0 / 7 | 29 | 29 |
| Central | 2 / 5 / 22 | 53 | 40 |
| South | 1 / 0 / 11 | 37 | 37 |

The [groups](ranges.json) follow terminal county. The earlier shortlists included public land and had different coverage. The 13 central endpoints below rank 40 remain in the [path ledger](paths.jsonl.gz).

The eleven county services returned 879,895 records. We retained polygon geometry only. Jackson had 437 records without usable polygons. Only covered land was searched. The county polygons were clipped to Census boundaries and stripped of PAD-US 4.0 nonprivate fee and trust, public BLM SMA and Census AIANNH land. This leaves 35,039.01002483579 km² mapped as potentially private. County hashes identify the exact unions. Unmapped gaps cannot establish a negative result.

The S1 hint scheduled 552 entire 12 km windows. In 93, a previous complete unrestricted traversal showed no possible starts. Restricting the graph cannot add any. The other 459 windows used the #638 adapter and S2-P on an unmasked 3 km terrain apron. The provisional floor is used at the top only. Every retained path was checked against the complete county unions. Only a layout's own footprint can supply its accepted floor.

The parcel ledger uses local zero-based row indexes to join contacts and adjacency within each county. These indexes are not parcel identifiers. The lot field carries the county identifier. An anchor contains the endpoint or covers at least half the route. The neighbour search includes contacts within 5 m. Only a positive shared edge and matching ownership records allow expansion. Owner fields were compared in memory. Each source's boundary depth and width must both stay within 5 m before clipping. The edge check requires a USFS or BLM neighbour in both PAD-US and SMA.

The [prior ledgers](citations.json) include the Deschutes pair WEC-41017-1710000000101-1710000000103. [OpenSkiMap](operating.json) lists all seven named areas as operating. The screen uses the polygon when available and mapped runs and lifts for point locations. It can exclude operating terrain but cannot establish affiliation clearance. The value flag uses the prior Wyoming screen's $1 million threshold where totals exist. Improvement values above zero are flagged. Missing data stays unknown.


## Oregon results

All 15 measured layouts failed. Six had complete USGS native coverage. Nine more had complete DOGAMI coverage on the buffered analysis grid. No layout qualified for 5 m discretion.

- Klamath R-3707-00000-03500-000 had the longest return at 238.57421875 m. It provided 129.78273260180595 m above the floor and 1.1943347712230488 days. Another Klamath lot returned 178.1251220703125 m with 66.71027088673463 m above its floor and 0.8670161074659262 days.
- Clackamas 64E 02400 missed only the return gate. Its 81.1873779296875 m return fell 68.8126220703125 m short.
- The Jackson County lot 401E000000200 intersects operating terrain and is excluded as resort or club land.

The 106 parcel checks produced 45 distinct anchors. We checked neighbours for 185 lots in total. The [47 layout records](layouts.json) retain six unresolved edges, one missing R0 floor, three prior citations and 22 pending lidar checks. Six of the pending layouts had no USGS 1 m product in the catalog. Sixteen were beyond the 15-layout limit. The queue considered single lots first, then connected combinations, in descending corridor rank within each size. This is not a regional closure.

Acquisitions totalled 2,509,972,196 bytes. The largest run used 684,806,401 bytes and the lowest recorded free space before a request was 9,593,118,720 bytes.

## How to replay

Use the project GIS environment with scripts and data/gate76d on PYTHONPATH. The adapters read the existing v20.74 and v20.76 raster and upper-bound caches and the compiled gate74 engine. Run the stages serially. A county is ready only when its object count and unique ID count agree. The scan can resume by skipping complete cores. Ranking requires all 552 records. The scratch directory holds geometry, hashes and de-identified adjacency. Source ownership fields are never written to disk.

```sh
mkdir -p /tmp/sr93a
python data/s2p90/calibrate90.py > /tmp/sr93a/cal
for stage in init extra pages dissolve schedule unions scan recover fields agencies sources rank contacts land lidar
do
    python scripts/snowrecon_absaroka93.py "$stage" || exit 1
done
python scripts/snowrecon_absaroka93_dogami.py
python scripts/snowrecon_absaroka93.py publish
python -m pytest -q tests/test_absaroka93.py
node tests/absaroka93_browser.cjs
```

The [controls](controls.json) reproduce the accepted Baker and Lake comparisons for the [Oregon bare-earth mosaic](https://gis.dogami.oregon.gov/arcgis/rest/services/lidar/DIGITAL_TERRAIN_MODEL_MOSAIC/ImageServer). Each difference in return and vertical is below 0.5 m with the same steep class. The fallback uses the existing 3 ft export and 3 m analysis grid, overlapping margins, a 5 m coverage buffer and a full-layout rerun. USGS coverage is retained separately. The state mosaic can span acquisitions. For these layouts the exposure figure counts steeper terrain above the descent within 100 m. It is a screening measure only.

The calibration reproduced Sweet Grass and the Yellowstone Club exclusion in both S2 and S2-P. Source pins are 0105f964 and a8a61903. The [transfer log](disk.json) groups acquisitions by run. No shared module, claim, tier or score changed.
