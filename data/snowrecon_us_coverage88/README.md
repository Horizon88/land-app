# Wyoming and eastern Oregon coverage · v20.88

[Phone cards](../../docs/snowrecon_us/coverage88/index.html) · [Five-station list](../../docs/snowrecon_us/coverage88/five.json) · [Window ledger](inventory.json)

**No new pass.** All 10 Wyoming and six Oregon layouts measured on native 1 m terrain failed. Coverage counts describe terrain windows. Parcel identity, ownership, access and lower-ranked alternatives remain open where marked.

**Carbon** stays at `review: easement terms pending (recorded instrument)`. Keep the single preferred layout from #615. The 1998 easement closes public access. The recorded instrument belongs on the supervisor’s manual batch. No new Carbon inquiry was made.

## Wyoming

All 1,859 state-intersecting 12 km windows in EPSG 5070 are accounted for. Of 1,546 full scans, 493 came from #595 and 1,053 ran in 18 new batches of up to 60. Each full core has 1,440,000 finite 10 m cells. The remaining 313 have conservative upper-terrain exclusions. For each padded source set, the highest non-approximate USGS 1/3 arc-second tile maximum plus 1 m was below the lowest possible provisional floor plus 150 m. The floor search extends from the window center by the nearest qualified node distance plus twice the 9 km half-diagonal (9 km in each axis) plus 1 m. See [tile statistics](tiles.json).

The inventory reuses #549 nodes and four operating or nearby exclusions. #554 was a layout proxy, with no additional core. The [ranked paths](wy.jsonl.gz) retain earlier #568 and #591 references. #603 supplies the prior #595 land retries. SEARCH-GATE-2 keeps paths using the 0.9306833983331612 calibration percentile and ranks by the 0.7617123451188657 median. S3 requires 50 m of upper terrain and a high point at least 150 m above the provisional floor. Neither snow-mask clipping nor a return-bottom floor test applies. Only the exact footprint can qualify for R0.

Of 10,621 new terminals, 10,290 were public, 50 had public bases and less than half outside, two cited #568 and 279 reached parcel lookup. These returned 252 contacts, 26 without eligible edges and one missing geometry (`-95_210.672386`). [Preliminary land checks](wy-land.json) cover 129 roots and 86 neighbour rings. [Polygon checks](wy-parts.json) found 26 of 142 identifiers on multiple geometries. The [final layout ledger](WY-terrain.json) supersedes preliminary land labels.

| Wyoming outcome | Layouts |
|---|---:|
| Identity review | 18 |
| Lidar cap or overlapping alternative | 17 |
| Failed at 1 m | 10 |
| Floor near miss | 5 |
| No R0 floor | 4 |
| Resort or club exclusion | 3 |

The longest measured Wyoming return on 34180520002700 + 34180520003500 was 63.457763671875 m, with 20.28639740892072 m above floor and 0.38696389267862447 days of capacity.

### Separate five-station decision

The 16 #615 footprints all have five qualifying GHCN records and r² of 0.7969245888625947. Six returns measured 234.4580078125 m, four measured 172.336669921875 m and six measured 105.691162109375 m. The list includes station records, original figures, exposure and travel distances. All remain `floor_near_miss` for Edmund’s R1/R2 decision. None is a candidate or a new measurement.

## Eastern Oregon

All 542 cores across Wallowa, Baker, Union, Grant, Umatilla and Harney were fully scanned. #550 and #556 supply prior nodes and parcel evidence, #572 and #578 the scans and #587 the apron work. Harney has two stations and no R0 floor. The separate 38 Northwest cores from #595 and #603 remain `partial_final (nodata)` outside this count.

[Ordered batches](batches.json) continue below #587’s shortlist. A stop requires three consecutive groups of 20 with zero uncovered corridor length on both PAD-US and SMA.

| Range | Checked | Wholly public | Parcel lookup | Left after stop |
|---|---:|---:|---:|---:|
| Wallowas | 820 | 780 | 40 | 3,454 |
| Elkhorns | 1,360 | 1,200 | 160 | 3,156 |
| Blue Mountains | 41 | 40 | 1 | 0 |

The first two ranges met the stop rule. Blue Mountains exhausted the list. [ORMAP checks](or-land.json) retain three unidentified polygons by area. Only Grant supplied the ownership field used for grouping. A tax contact alone never joins lots. Of [65 layouts](OR-terrain.json), 33 have unresolved boundaries, 17 are floor near misses, nine have no R0 floor and six failed at 1 m. Baker 08S38E2600500 had the longest measured return at 92.4476318359375 m, with 1.9642217081827766 m above floor and 0.004820924556817052 days. Two prior #587 sites reused identical native tiles.

## Interpretation and checks

We checked the 5 m boundary allowance separately for each lot and layer. Within rank, one to three lots take priority, then larger footprints and fewer lots. Each measured layout uses distinct lots, verified USGS native terrain with a 5 m buffer and the #595 analysis at 3 m. The cards include seven travel distances per measurement. Microsoft building footprints intersect five measured Wyoming layouts and two Oregon layouts. Three measured Wyoming layouts carry high-value flags. Baker values are unknown.

OpenSkiMap can flag operating terrain but cannot clear a parcel. [Operating-area comparisons](affiliation.json) covered 16 areas within 20 km of unambiguous qualified Wyoming layouts. One lookup at 1697.592713059953 m had a service error. Entity and complete mailing matches on operating terrain exclude 41163530000200 and 41163530000300. No personal fields are published. The [summary](../../docs/snowrecon_us/coverage88/summary.json) keeps 19 exclusions last, including Wallowa 204905-6400. Unresolved affiliations and unverified legal or sale terms remain unknown.

[Controls](controls.json) pin the unchanged M1 module at 0105f9648868dce15ed3caf315d675a05dd22e5d. Sweet Grass reproduces the trio at 2236.420707153126 m floor, 482.558837890625 m return and 804.4054647218741 m vertical with steep review. Yellowstone Club sorts last. No tier, claim or scoring edits.

The [transfer log](meter.json) records 9,636,559,322 bytes across runs. The largest run used 1,091,550,815 bytes against 2 GiB. Minimum free space before acquisition was 6,622,191,616 bytes. The builder in scripts/snowrecon_coverage88.py uses the earlier terrain and parcel caches. Its init, headers, scan and inventory stages precede land work. The terrain_WY and terrain_OR stages consume the verified land queues. Run the following from the repository root in the GIS and browser environments to check the published evidence without reacquiring terrain.

```sh
PYTHONPATH=scripts:data/gate76d python -m pytest -q tests/test_coverage88.py data/gate76d/test_module.py
node tests/coverage88_browser.cjs
```
