# Carbon, Wyoming · 1 January 2027

**Unresolved.** A and A+B reproduce the same 172.336669921875 m return. The route and the entire straight connection to the mapped track fall inside a perpetual conservation easement on A. The available maps cannot establish permission to use either.

[Phone cards](index.html) · [Measurements and source URLs](carbon.json) · [Oregon retry log](oregon.json) · [Separate scope diagnosis](scope-digest-diagnosis.md)

## Resort and ownership checks

| Check | Finding |
|---|---|
| OpenSkiMap | Seven operating footprints within 100 km, 109 lines. Nearest 30,548.642533557773 m from A. Snowy Range 44,610.355613067295 m from A, 41 lines. These are polygon distances in EPSG:5070. |
| Operating records | Three usable county intersections. No entity or mailing match. Earlier state and Routt overlay had five usable out of twelve, none matching. No usable state tuple at Snowy Range. Comparisons in memory only. |
| Permit boundaries | Zero A+B envelope hits on each of three candidate ArcGIS layers. Medicine Bow and Snowy Range catalogue searches found no applicable official polygon. Local permit extent unknown. |
| Private clubs and developers | The 1 January Wyoming IRS screen had no match among 41 ski or club records. The 5,237 other exempt entities cannot trigger exclusion. Corporate control and indirect interests unresolved. |
| Plats and development | Seven county services identified. No separate subdivision or easement service located. RAM zoning on both. Subdivision status unknown. County 2025 assessments of $61,116 and $96,915. Zero improvements, zero mapped building area and neither absolute nor relative high-value flag. Physical condition unknown. |
| Recorded class | Ranch entity. County and state each group A and B together. Names differ across sources despite matching postal comparisons. Current legal identity unresolved. |

These checks combine the [January screen](../../../data/snowrecon_us_carbon86/screen.json) with new county and permit intersections. A negative match cannot resolve missing records.

## Same-record search

Nine directed contacts around A and B, 34 including N1 and N2. The [block table](carbon.json) retains gap, shared edge, overlap, record agreement and flags for every contact within 5 m. An edge must have positive length. A shares 2,346.417570015496 m with B, 409.45240574931177 m with N1 and 1,128.2546450744346 m with N2. The eight combinations retain A and vary its three immediate same-record neighbours. N18 is an improved second-ring contact with N2 along 8,722.495579207587 m. Further expansion beyond the immediate ring is unresolved.

PAD-US fee and BLM surface management were tested separately against original county outlines using #668. A, B and N1 keep their narrow overlaps. N2 retains the remainder after removing larger encroachments. The conservation layer is a use restriction, separate from this clipping.

| Layouts | Own-footprint stations | r² | Result |
|---|---:|---:|---|
| A and A+B | 6 | 0.8006402793054568 | Floor 2538.4987230043735 m |
| A+N1, A+N2, A+B+N1, A+B+N2, A+N1+N2, A+B+N1+N2 | 5 | 0.7969245888625947 | Multipart, insufficient stations. No floor or replay. |

USGS 1 m native identity held for 18,102,798 valid cells with zero differences. Both #689 replays start at 2678.309814453125 m, 139.81109144875154 m above the floor. Capacity increases from 7.357668670381147 to 9.755055926943312 days. Both paths avoid sustained sections over 35°. Across A and A+B respectively, 0.8040337621569686% and 0.8955126267439886% exceed 35°, with a 57 m longest stretch. The D8 screen flags 584 m² above the return up to 49.71110153198242°. Avalanche safety remains unknown. Seven travel distances for each layout appear on the cards.

## Easement and access

| Source | Classification | Public access |
|---|---|---|
| NCED | 1998, private land, nonprofit holder, environmental purpose, perpetual | XA closed |
| PAD-US 4.0 Wyoming | Two conservation records, nonprofit management, one explicit nonprofit holder | XA closed and UK unknown |
| Wyoming Easements 2019 | Permanent easement | Unknown |
| Wyoming public conservation layer | CE | Unknown |

NCED covers 9,253,173.654409988 m² and 3,710.9924373837903 m of A’s boundary, plus 31,775.19000318258 m² and 1,551.584313770033 m of B’s boundary. See lots → easements for all four independent overlays in EPSG:5070. Overlapping sources are never summed.

Both layouts have the following intersections with each layer, measured in UTM 13N on the replayed lines. The older projected line lengths in the county dossier use a different projection.

| Segment | Metres on A and under easement | Metres outside A | Classification |
|---|---:|---:|---|
| Descent | 516.8528137431324 | 0 | Private |
| Cat | 516.8528137473118 | 0 | Private |
| Straight connection | 213.84014163257362 | 0 | Mapped track proximity only, road of record unknown |

The native road distance is 213.84014163389713 m before coordinate round-trip. The connection stays 4,986.568890823059 m from mapped county linework. The [earlier approach trace](../../../data/snowrecon_us_carbon86/road.json) is a separate route to the lot edge. It spans 3,668.0020327779043 m via other parcels, including 312.7524492248758 m of state board overlap, ending within 1.1201255174142872 m of county linework. Through access and county plowing are unknown. [WYDOT District 1](https://www.wyoroad.info/highway/conditions/Dist1.html) reported two seasonal WY 130 closures on 30–31 December 2026. Neither segment is known to be required.

**terms_unknown (NCED, PAD-US, Wyoming layers, county GIS).** Private tree cutting, grading, snowcat operation and construction rights are unknown. The earlier BLM acquisition intersection is 0 m² for each footprint. Exchange history, reservations and deed limits are unknown. Four public listing snapshots checked on 1 January 2027 had no point inside or within 250 m. Current sale status unknown. No denied pages retried or documents requested.

## Oregon 11–22

One TNM query per layout after Carbon. Rank 12 returned the same single USGS product with all 3,734,881 required cells previously missing. Rank 11 and ranks 13–22 returned HTTP 504. No new native replay was possible. All twelve remain pending. The [log](oregon.json) separates failed lookups from unchanged products, with prior native missing-cell counts and UTC timestamps. State lidar remains outside the two-control gate. Park and Ruby retain [the prior below-floor findings](../provenance115/index.html).

## Replay

Use a fresh SNOW_NEIGHBOUR_WORK scratch directory with a copy of the shared calibration cache under cal, the existing Wyoming PAD-US and OpenSkiMap caches and the dependencies from the prior lidar audit. Keep shared originals. The acquisition reader checks free space and cumulative transfers before each request. Stop on a changed catalog or native digest for verification.

```sh
root="$SNOW_NEIGHBOUR_WORK"
PYTHONPATH=scripts:data/gate76d:data/s2p90 python -c 'import os, calibrate90 as c; c.cal.W=c.Path(os.environ["SNOW_NEIGHBOUR_WORK"])/"cal"; c.cal.DOC=c.cal.W; c.run()' > "$root/cal.log"
python scripts/snowrecon_carbon116.py block search maps affiliation permit_catalog permits services conservation layers sale lidar measure evidence oregon publish
env -u PYTHONPATH -u SNOW_NEIGHBOUR_WORK python -m pytest -q tests/test_carbon116.py tests/test_provenance115.py tests/test_o19_114.py tests/test_mt163.py tests/test_residual114.py tests/test_queue113.py tests/test_ravalli112.py tests/test_mtfinish.py tests/test_queue112.py tests/test_mtqueue111.py tests/test_report110.py tests/test_reach109.py tests/test_idwa111.py tests/test_idwa110.py tests/test_c68.py tests/test_rescreen106.py tests/test_se103.py tests/test_edge102.py::test_permitted_slivers tests/test_corners97.py::test_sweet_grass_corner tests/test_corners97.py::test_frozen_inputs tests/test_king101.py tests/test_eor100.py tests/test_id98.py tests/test_id95.py tests/test_ranges79.py tests/test_coverage88.py tests/test_private90.py tests/test_union90.py tests/test_warners96.py tests/test_search_gate2.py tests/test_regate74.py tests/test_blocks_ut_nv_id.py::test_replay_claims_and_budget tests/test_us72.py data/s2p90/test_private.py data/gate76d/test_module.py tests/test_wa_lpc_pdal.py::test_ground_and_controls tests/test_or3_wa_native.py::test_two_control_gate tests/test_lidar69.py::test_closure_and_gates --tb=short && node tests/carbon116_browser.cjs && node tests/provenance115_browser.cjs && node tests/residual114_browser.cjs && node tests/queue113_browser.cjs && node tests/queue112_browser.cjs && node tests/idwa111_browser.cjs && node tests/idwa110_browser.cjs && node tests/c68_browser.cjs && node tests/se103_browser.cjs && node tests/rescreen106_browser.cjs && python scripts/check_snowrecon_story.py
```
