# Montana · five-station recovery · v21.19

No new lead or lidar request. The 60 km radius, six-station minimum and r² ≥ 0.4 are unchanged. Only the two Sweet Grass layouts retain a qualifying floor. Both 180496 triples are floor-sensitive. Neither has a route floor.

## Results by original layout

| Original lots | Addition | Sixth station before → after, km | Shift, m | Evidence |
|---|---|---:|---:|---|
| 18049621201010000 + 18049628101010000 | 18049620101010000 | 60.412495 → 59.727358 | 685.825860 | Estimated return 171.213623 → 204.492554 m |
| 18049628101010000 + 18049629101010000 | 18049620101010000 | 60.397561 → 59.748960 | 690.958600 | Estimated return 168.791504 → 204.489990 m |
| 40111705101010000 | 40111708101010000 | 60.658178 → 59.874243 | 804.582368 | Archived return 134.627441 → 482.558838 m |
| 40111705101010000 | 40111708101010000 + 40111707101010000 | 60.658178 → 59.734373 | 1199.576588 | West increases the pair’s archived capacity from 4.742420 to 7.797399 days |

The native replay in #765 places the full 423.443292 m return line on 18049628101010000. Lots 20, 21 and 29 carry 0 m. Lot 28 alone has five stations, with the sixth 60.857027 km away. Both original pairs have five stations. The table’s 10 m estimates are historical. Lot 20 contributes capacity in the fixed-floor experiment but does not extend the measured route.

**Sensitivity only.** Adding lot 20 moves the two fit centers as shown above. The six-station union fit gives r² 0.7242474679770277 and 2195.7998660534745 m. It cannot establish start clearance, usable vertical or capacity. Neither layout receives discretion or promotion. The added lot shares 1209.427420 or 1210.382108 m of edge. Resort and club affiliation and winter access remain unresolved.

Sweet Grass is a read-only control. The trio reproduces 2236.420707153126 m floor, 482.558837890625 m return and 804.4054647218741 m vertical. Steep review remains open. The archived trio has 11.132407% above 35°, longest section 212.823376 m and 0 m² in its archived overhead-return test. The 749.447575 m mapped road gap does not establish access. [Prior land and affiliation review](../../docs/snowrecon_us/sweetgrass-rule10/sweet_grass.md) and [due diligence](../../docs/snowrecon_us/sweetgrass-rule7/refresh.md) remain unresolved. The original north lot still lacks a floor. Its historical terrain figures are comparison evidence only. No new reported or picked plot.

## Population and coverage

- [Population](population.json) gives all 1,075 replayed original lot sets, source PRs, exact fits, ordered qualifying stations, distances, true bearings, P90 or archived native return where available, and reasons. The 23 rows from #738 and 83 from #746 are included. Earlier sources include rank audits, the #591 western Montana survey, #611–639 field ledgers and #656, #660, #668 and #676 corners. A sorted lot set is one key. Repeated source fits are checked separately before deduplication. A whole-block hint or high point cannot replace a layout centroid.
- [20 further #611 records](missing.json) have no archived centroid and incomplete FSE-19 parcel geometry. Their n = 5 remains unresolved. Six have archived native returns no greater than 119.053955078125 m and fourteen lack a native figure. No station distances inferred. The one five-lot FSE-19 comparison with 175.677124 m return is located by #632 and cannot extend beyond five lots.
- 118 originals met both requirements. The sixth station had to be within 65 km, with calibrated P90 ≥ 130 m or archived native return ≥ 140 m. Of 957 others, 671 lack comparable terrain evidence, 227 fall short on terrain and 59 meet terrain but exceed 65 km. Distance failures are also recorded for the first two groups. Regional corridors count only when fully inside the layout. Uncalibrated older card values are excluded.
- [Extension ledger](extensions.json) joins each original to [alternative fits](extended.json) by sorted lot keys. 96 originals had extensions. Of the other 22, 19 had no more same-block positive edges, two depended on 0 m shared edges and one already contained five lots. The search grows verified positive edges only, up to five lots. A role requires isolated evidence. Coarse return gains must exceed one 10 m grid interval to avoid crediting small changes in raster alignment. Road roles require crossing the 1,000 m threshold. Archived capacity comparisons use the same benchmark series.
- 1,213 original-to-extension comparisons include 1,027 missing-cache comparisons across 412 distinct lot sets. The cached edges establish adjacency but do not supply a retained polygon or union centroid. These stay unresolved. Of 186 comparisons with fits, 158 lacked evidence for every addition and are rejected as centroid_only, 24 failed R0, two were floor-sensitive and two recovered a floor. Distances for the union of both station lists are ordered before, after. No original is overwritten.
- [Terrain](terrain.json) covers all 21 original full-footprint fits, including rejected diagnostic alternatives. Six use archived native results, twelve have estimates and three lack exact terrain and verified added-lot roles. The screen does not enforce a return-bottom floor or clip to a mask. No new site reached native measurement. No new stop enumeration, score, pass or tier change.
- [Travel](travel.json) covers 1,117 distinct mapped lot sets. Distances are straight-line km. The map uses the original point where an alternative repeats the original lot set. Unlocated records retain prior travel figures separately. [Disk log](disk.jsonl) records scratch cleanup and zero remote source requests.

## Reproduction

Run from the repository root with the existing GHCN and travel caches. The generator reads the pinned US floor implementation and refuses network connections. The shared gate, cited ledgers and prior packages are read-only. Run the target indexer after registering the report.

```sh
PYTHONPATH=scripts:data/gate76d python scripts/snowrecon_mt119.py
node scripts/dossier_targets.mjs
PYTHONPATH=scripts:data/gate76d python -m pytest -q tests/test_mt119.py tests/test_dossier_privacy.py tests/test_corners118.py tests/test_search_gate2.py
node tests/mt119_browser.cjs
```
