# Montana ranks 261–327

[Ranking replay](ranking.json) · [R0 fits and travel](sites.json) · [Cluster contacts](clusters.json) · [Affiliation checks](screen.json) · [Meter and free disk](sources.json)

Only ranks 294 and 324 qualify for R0. All 23 fits used the existing 60 km station inputs before terrain acquisition. Rank 321 has five stations and r² 0.7383176414764251. Rank 261 has six but r² 0.3525256911659188. The other 19 have fewer than six. Unqualified rows retain prior return separately with unknown snow-supported vertical and days.

## Prior records

The [#406 adjacency inventory](../snowrecon_us_neighbour_evidence/adjacency.json), [#431 corners](../../docs/snowrecon_us/fs-edge/mt-corners/audit.json) and [#460 exposure follow-up](../snowrecon_us_exposure/finish.json) did not supply the three priority footprints. Ranks 264 and 314 are outside the 23 and remain covered by [#431](../../docs/snowrecon_us/fs-edge/mt-corners/FSE-12-MT-60E3C205A81184DA.json) and [#460](../snowrecon_us_exposure/finish.json).

### Rank 294 · [Meagher](294.json)

[#391](../snowrecon_us_neighbour_lidar_msla_meagher.json) already measured the same four lots as an alternative to FSE-41-MT-8D1F445629539F15. Its 11-entry inventory and 11 comparisons used the parent floor. The new 15-entry ledger starts from all four ranked lots. Eight lots qualify for same-block comparisons. The improved, high-value corner-only lot 47169805101010000 is excluded. The ranked layout includes improved lot 47169809101010000.

| Exact four-lot footprint | Floor (m) | Return (m) | Supported vertical (m) | Days |
|---|---:|---:|---:|---:|
| #391 parent floor | 2049.9575065819927 | 183.8560791015625 | 223.40943677738233 | 5.198648108376854 |
| Current R0 | 2130.1652553944823 | 155.6173095703125 | 143.2016879648927 | 3.9189614663430854 |

Both give the same supported top elevation. The higher floor removes 80.20774881248963 m of supported vertical. The new comparison also refits the return on the clipped footprint and current analysis grid. It misses 150 m vertical by 6.7983120351073 m, outside discretion by 1.7983120351073 m. The mapped base is 2127.0167065553806 m from road despite road contact elsewhere. The earlier pass and claim stay unchanged.

All 73 comparisons fail, including all 11 earlier lot sets. The pair 47169810101010000 + 47169811201010000 comes within 353.06778758331416 m of a road. Adding 47169809101010000 reaches the road. Both layouts retain the four-lot return and supported vertical with 3.0441135763621685 days. Both mapped routes avoid sustained steep cells. The high corner on 47169811201010000 is at 2273.654052734375 m, 0.5202136024481993 m from forest.

### Rank 324 · [Deer Lodge](324.json)

The [earlier check](../snowrecon_us_fs_edge_mt_lidar.json) remains pending. Two native 1 m windows provided zero of 9,689,497 required cells over the four-lot search area. The ranked single has 0 of 1,839,764. All eight exact sets remain pending. The [#510 QL2 controls](../snowrecon_us_rank_mt61/deerlodge.json) concern these same projects. Neither passed both independent return and vertical checks within 0.5 m. No state or 10 m substitution. The forest boundary touches this lot, but there is no verified high cell or route.

## Method

The requested four prefix groups covered 47 distinct lots across the pinned ranks. For each group, retain every pair distance and shared length. Join only equal recorded blocks on an edge or qualifying overlap. Evaluate connected subsets containing a current lot up to five lots. None of 33 joint R0 fits qualified (31 in 07407, one each in 56439 and 56406, none in 07383).

For the two qualified sites the search starts separately from each ranked lot. Every layout must pass both depth and width at 5 m on every lot across Montana, PAD-US and BLM SMA. Subtract public surfaces, check connectivity again and refit R0. Native USGS COGs are read directly and checked for 1 m resolution, window coverage and pixel SHA-256. The 3 m route analysis keeps the cat and return lines separate. Steep runs trigger review only when both lines avoid sustained cells. Exposure uses the native 1 m D8 calculation. Travel comes from each private layout.

No eligible lot matched the cadastral references or 218 selected Montana IRS records, or intersected a mapped operating footprint. Official boundaries, subdivisions and corporate affiliations remain unresolved. No promotion, tier or claim changes. The IRS and OpenSkiMap method is pinned at 7d12026f. Identity comparisons stay in memory.

## Replay

Use fresh ignored scratch with cached R0, road, access and control inputs and the pinned Git objects available.

```sh
mkdir -p .west/r65
node scripts/rank_mt65.cjs > .west/r65/ranks
python scripts/snowrecon_rank_mt65.py floors collect clusters triage land maps cad rule10 grid native deer meagher publish
node scripts/rank_mt65.cjs --verify
python -m pytest -q tests/test_rank_mt65.py tests/test_rank_mt63.py tests/test_rank_mt61.py tests/test_rank_mt59.py tests/test_snowrecon_sweetgrass.py tests/test_rule10_us34.py tests/test_exposure.py
node tests/rank_mt59_madison.cjs
node tests/rank_mt65_browser.cjs
```
