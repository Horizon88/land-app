# Revised floors, Sweet Grass and Montana coverage

[Review cards](../../docs/snowrecon_us/review84/index.html) · [Comparison](../../docs/snowrecon_us/review84/review.json) · [Sweet Grass](../../docs/snowrecon_us/review84/grass.json) · [Regional results and disk log](../../docs/snowrecon_us/review84/field.json)

## Supervisor review

FSE-19-MT-5C0A3CA49977601A was published as a lead with open items. Its own snow floor rises from 1946.9524480597918 to 2013.8242580406386 m. Supported vertical falls from 206.07782537770822 to 139.2060153968614 m, **10.793984603138597 m short**. The 175.6771240234375 m return stays fixed. The earlier steep terrain review becomes a failure in this comparison. No live decision, tier, score or claim changed.

Of #600's 1,595 flags, 123 Cascades records are assigned to UsaC. The other 1,472 have 7 losses of eligibility (5 steep reviews and 2 terrain passes) and 1,465 unchanged eligibility classifications. The latter include 12 failures moving to near and one discretion moving to failure. Both detailed outcomes are shown. Zero new candidates, M1 entries, floor near misses or losses of R0. Only the lead above was published among the seven. See #596 at 4a1e871c and the Cache control at 7761b48c. The excluded controls appear last.

Rebuilt each footprint from its cited parcels and matched the audited station count, r² and unrounded floor. The fits table is keyed by that floor. Where no current fit matched the old value, nearby station sets were searched for an exact match to the historical regression. This identifies a compatible set, without establishing the historical sample location. Kept the existing terrain, routes and capacity fixed. Shifted supported vertical by old minus new floor, constrained to zero through relief. For an old relief-capped figure and a rising floor this is a conservative lower bound. Those rows remain in the same eligibility class. The shared module is the 0105f964 version. The comparison creates no new lidar result.

## Prior land holds

All 57 reviews meet the per-lot 5 m test on PAD-US, SMA and state land. Maximum width or depth is 1.2790549919621497 m. The identical native grids and private clips stand, with no additional lot drop or survey trim. Affiliation remains unresolved. Two previous Phase 5 gaps remain pending at 1,343,195 and 496,108 cells. TNM returned the same empty tile and the alternate survey lacks two verified controls. MT-U08 joins rank 396 to DNRC lots 13117733101030000 and 13117733101040000. The pair has seven stations and r² 0.3415782766857998, below R0.

## Sweet Grass first

The #404 trio and Base + East are citations. The benchmark stays together at 2236.420707153126 m floor, 482.558837890625 m return and 804.4054647218741 m vertical with steep review. The first ring contains 12 neighbours, including two in the same group. The second adds 22 distinct lots. The ledger includes contacts, other connected lots, parcel classes and individual boundary evidence. Operating areas, IRS classification and in-memory operating parcel matches were checked. A negative match alone cannot clear affiliation.

Of 49 layouts, 13 cite #404. Ten new native measurements yield five failures, three steep reviews and two unresolved land reviews. Base + south + next south has 442.446533203125 m return and 417.22528894062407 m supported vertical, matching Base + East. The other review has 237.67529296875 m return and 233.92450769062407 m supported vertical. Neither is a new lead. Cards retain return exposure, both routes, road reach, travel and unknown diligence fields.

## Coverage

The [Crazy Mountains boundary](crazy.geojson) uses connected 3DEP relief around GNIS Range 781867, with the exact method in the feature. It contains the cited trio corridor. All 12 intersecting inventory windows were already covered. Other range labels remain approximate. Counts below cover only previously pending windows.

| Group | Full scans | S2 bounds | Kept corridors | Private roots | Layouts | Native results |
|---|---:|---:|---:|---:|---:|---:|
| Castles, Little Belts, Big Snowies, Highwoods | 111 | 0 | 268 | 3 | 15 | 1 |
| Absaroka-Beartooth | 33 | 0 | 429 | 3 | 11 | 0 |
| Southwest | 41 | 0 | 2728 | 13 | 57 | 1 |
| Front | 68 | 0 | 6319 | 31 | 187 | 0 |
| Other Montana | 256 | 1072 | 1983 | 4 | 17 | 0 |

509 full scans and 1,072 upper-terrain exclusions advance 1,132 to 2,713 accounted for in the 2,787 inventory. Of the rest, 62 were outside the prior scope and 12 remain pending because n50w111 returned HTTP 404. The [window ledger](windows.json) separates those statuses. The two compressed path archives hold 11,727 kept corridors with median ranking and endpoint reasons. The last 487 yielded 478 public bases and nine beyond 1 km. The first batch produced 94 parcel queries, 54 private edge roots, 176 lots and 287 layouts. The ten regional attempts yielded two native failures (118.307373046875 and 92.599365234375 m returns). Seven layouts share a grid missing 3,243,830 cells and one grid lacks 335,722 cells. These are grid counts, counted once per grid. Eight eligible alternatives remain outside the regional cap. The combined fit list includes 99 near misses including the cited north lot. No promotion.

For each remaining 18 km buffered square let R be its half diagonal and d the distance from its centre to the nearest #567 node. Any nearest node for a point in the square lies within d + 2R of the centre by the triangle inequality. Use the minimum floor over that superset. A non-approximate tile maximum or a source pixel maximum over the padded window bounds bilinear terrain from above. If even the maximum plus 1 m is below that minimum floor plus 150 m, no point can satisfy #567's upper predicate. See [source maxima and tiles](bounds.json). This never tests the return bottom or clips to a snow mask. Only the footprint fit decides site eligibility.

## Reproduction

Use the #600 environment with the shared tile and station caches. Each acquisition run reserves at most 2 GiB. The largest reserved 2,033,735,601 bytes and the lowest disk sample was 7,513,067,520 bytes. The runs table records minima and sample counts. Delete only this lane's scratch after checking outputs.

```sh
review=scripts/snowrecon_review84.py
bounds=scripts/snowrecon_bounds84.py
python "$review" stations fits compare land ladder review
python "$review" grass rings blocks affiliate candidates measure report_blocks
python "$review" region dem n47w111 n48w112 n48w109 n46w109 n45w113
python "$review" batch2 dem n48w111 n48w110 n47w109 n47w110 n49w111
python "$review" batch3 dem n48w113 n49w110 n49w112 n46w110 n45w109
python "$review" batch4 dem n45w110 n45w114 n48w114 n49w114
python "$review" region relief scan queue query sites stage blocks affiliate candidates measure report_blocks
python "$review" region bounds
python "$bounds" limits
python "$bounds" plains 104 105 106 107
python "$bounds" valley 108 109
python "$bounds" border 110 111 112 114 115
python "$bounds" assess
python "$bounds" residual
python "$review" extra
python "$review" stage report_blocks stats
python -m pytest -q tests/test_review84.py tests/test_audit82.py tests/test_search_gate2.py tests/test_id79.py tests/test_id80.py data/gate76d/test_module.py
NODE_PATH=.west/node_modules node tests/review84_browser.cjs
```
