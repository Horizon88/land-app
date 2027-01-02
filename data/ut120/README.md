# Weber and the Uintas · Forest edges

**v21.19: no terrain-clear extension.** [Part 0](prior.json) covers 299 prior sites, four adjacency checks, three without another layout and one centroid-only addition. This run recovered both Weber footprints. No verified lead or discretion case emerged. Sweet Grass and Adams remain unresolved.

## Weber · queued work first

SGID returned complete geometry for both additions. Both public-land cuts and the four own-footprint fits reproduce #740. The two extension rings include every contact within 5 m. Figures in [rings](rings.json) are metres and square metres. A shared edge must be positive and the complete entity and postal comparison must match. Partial matches stay separate.

| Block | Retained shared edge | Extension contacts | Anchor and pair return | Start minus floor | Road |
| --- | ---: | ---: | ---: | ---: | ---: |
| B04 | 806.6199851276677 | 20 | 135.5263671875 | −193.43314281124594 | 230.6047805284363 |
| B05 | 207.83055559532474 | 8 | 101.973388671875 | +90.7548660083362 | 755.5322617474752 |

Neither pair added return. The additional B05 match 170910058 touches 170910027 with 0 m shared edge and 0.0201066141330557 m² overlap. It cannot connect a third lot under the edge rule. The frozen Weber triple was untouched. [Footprints and flags](weber.json) and [native evidence](weber-results.json) retain both singles and pairs.

## Uintas · bounded search

We used the #740 county grouping and the two existing Uinta north windows in Summit. The county search includes the southern Ashley National Forest edge in Duchesne. These results do not exhaust the mountain range. The SGID search covered 812.34 km of simplified Forest Service edge in PAD-US. A 10 m discovery buffer accommodates 3 m line simplification. Exact distances use the original edge. No snow mask or return-bottom cutoff was used.

| County | Records | Prior or excluded | Missing ID | Beyond 5 m | Proxy available | Incomplete grid |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Summit | 124 | 123 | 1 | 0 | 0 | 0 |
| Duchesne | 241 | 82 | 0 | 17 | 139 | 3 |
| Uintah | 159 | 0 | 0 | 10 | 149 | 0 |
| Daggett | 153 | 0 | 50 | 3 | 100 | 0 |

[Inventory](inventory.json) keeps every record and reason. Unkeyed row numbers only identify source rows. Of 391 new keyed contacts, 274 had qualified fits, 30 were floor near misses and 87 failed the fit. Estimates are calibrated 15–25° paths. They can only rank a site.

The [13 anchor searches](groups.json) used up to four qualified seeds per county, prioritising terrain reaching the floor, plus the two largest P90 estimates where distinct. We checked 76 contacts. A unique county polygon had to overlap at least 99% of the larger footprint. Nine anchors had usable comparison records. Four remain unknown. Three distinct multi-lot groups had a complete in-memory match and positive edges. Each source was cut independently with permitted_footprint(). Wider overlaps were trimmed and remainders kept.

[Twenty distinct layouts](uintas.json) include the original singles. Two repeats are cross-referenced in the group table. Two clipped remnants lack complete 10 m coverage. Three estimates fell outside the 15 native checks. Every card carries a map link, built and value flags, OpenSkiMap proximity and seven travel distances. Thirteen layouts triggered the 25 km proximity check. No mapped intersection was found. Control remains unresolved. No site advanced to lead diligence or peak photography.

| Native check | Layouts | Return m | Start minus floor m |
| --- | ---: | ---: | ---: |
| U02-1 | 1 | 64.80810546875 | +104.21407511183497 |
| U07-1 | 1 | 44.263427734375 | +63.61300089308497 |
| U08-1 | 1 | 14.911865234375 | +121.60006143995997 |
| U09 single, two pairs and triple | 4 | 148.439453125 | −288.80255791643276 |
| U13-2 | 1 | 119.36962890625 | −180.27558534044874 |
| U01, U04-1 and U05-1 | 6 | No USGS 1 m product returned on TNM retry | Unknown |
| U10-1 | 1 | 579,761 of 1,360,825 required cells valid | Unknown |

The U09 return is 1.560546875 m short. Its start is below the floor, so discretion cannot apply. The [native ledger](uintas-results.json) includes steep runs, exposure and mapped road reach. Access rights and winter service are unknown. Missing coverage remains unresolved. The U10 follow-up catalog returned HTTP 504. No incompatible grid was substituted.

## Evidence and checks

- [SGID requests](sgid.json) record query extents in EPSG:32612 and 466,777 metered bytes. [Full meter](disk.json) includes unsuccessful requests and the original reads before the road replay. Per-layout new bytes refer to the last replay only. The full run used 140,038,606 bytes. Marked cleanup released 434,151,424 allocated bytes. No shared tiles were removed.
- Use the SnowRecon environment with scripts, prior lane dependencies and data/ut120 on PYTHONPATH. Start with run120.py in a fresh output directory, then the cached data/s2p90/calibrate90.py control. Run blocks120.py, native120.py weber and check120.py weber before forest120.py fetch. Follow with inventory120.py, dem120.py, group120.py pilot, group120.py, retry120.py and short120.py. Run native120.py uintas and check120.py uintas. The backup script handles missing Census road files and TNM failures. Preserve the disk ledger across stages and use the marked cleanup between stages and at end. Rebuild the public page via report120.py and the viewer index via scripts/dossier_targets.mjs.
- Run pytest on the scoped controls and data/ut120, then node tests/ut120_browser.cjs. The 390 px test follows the registered bar into Plot Swipe. The separate repo-wide browser sweep has a pre-existing stop at the Japan r16 bar. No edits to Japan, workflows, gate code, review branches or frozen packages.
