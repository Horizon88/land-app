# Western ranks 261–330 · 31 December 2026

**No new lead.** Of 37 assigned ranks, 22 have fewer than six stations and 13 more fall below r² 0.4. Two Washington sites have a snow floor. Neither has enough usable 1 m data to complete the terrain checks.

[Adams 157](adams.json) remains on hold for Edmund’s decisions on the challenged business search and the official permit boundary. Both layouts retain their measurements, NCED percentages and unknown access status from [the previous handoff](../snowrecon_us_rank63/handoff.json). No further Adams queries or measurements were made.

## Order of checks

The frozen [ranking](ranking.json) replays b9b95575. The [site records](sites.json) include seven travel distances and the GHCN USS station list for each centroid within 60 km. An undefined r² is null. There is no substitute floor. The independent Nevada calculations were as follows.

| Rank | County | Stations | r² |
|---|---|---:|---:|
| 274 | Elko | 4 | 0.9243608616391497 |
| 281 | Humboldt | 3 | 0.9845196196472763 |
| 303 | Elko | 5 | 0.30333091252344213 |

The three pinned operating extracts were checked before terrain analysis. No parent entered the 5 m exclusion. Rank 317 was closest at 269.45807723517765 m. All 21 within 20 km and the remaining Bonner rank were screened, as was the more distant qualifying rank 277. Absence of a mapped hit cannot establish clearance.

All five IRS extracts were reachable. The #508 club selection uses subsection 07 or NTEE N68. Only exact normalized names or complete mailing tuples count. No positive match was found. An incomplete result means one or both comparisons could not be completed. The Klickitat block test compares a nonempty name plus the complete normalized county field in memory. A matching block does not establish parent-company affiliation. The review stores only classification, anonymous block numbers, flags and geometry measurements.

- Bonner zoning and subdivision layers were checked. Klickitat zoning and Wallowa industrial/commercial zoning returned no intersection on the checked footprints. Coverage is incomplete. The public Lake and Modoc searches yielded no applicable zoning or subdivision map. Grant parcel zoning was checked. The official permit and development checks remain unresolved.
- Chelan parcel and zoning metadata timed out on atlas.co.chelan.wa.us. Ranks 262, 295, 302, 312 and 313 retain pending_retry. Washington state data show a positive improvement value on 241910130000 at 313. At 266, 06111900000200 has improvements and at least three times the local median assessed value per acre. Missing fields are unknown.

## Connected layouts

[Adjacency](adjacency.json) covers 172 same-state pairs. Cross-state pairs were checked for intersection. Only Grant 273 and 296 connect, with 2017.5247899153337 m of shared boundary in the deck geometries. The county records gave four distinct comparison blocks. All 15 subsets including the four-lot union have five stations. The nearest pair of South Cascades sites is 306 and 322, separated by 4705.756819421123 m. Neither Idaho contact from #514 occurs here. Both are listed for the previous ranks, including the corner-only contact.

The county ledgers have 27 and 17 lots, including the two parents in each. Connected same-block layouts include at least one parent lot. The seven and five eligible lots respectively give 69 exact sets up to five lots. Each set has its own fit and travel distances. Boundary review takes precedence over a larger reserve. PAD-US and SMA are checked separately per lot. The forest distances and high corner fields are in each site's details.

| Rank | Floor (m) | Boundary review | Pending lidar | Four or five lot reserve |
|---|---:|---:|---:|---:|
| 277 | 1160.9740492629066 | 49 | 3 | 0 |
| 306 | 1114.7117664195757 | 0 | 12 | 5 |

At 277 the original pair includes 03111900000100 with a PAD-US overlap of 1084.9089098713002 m² at 19.24278917306373 m depth. Adjoining 03111900000200 has 1786.5093976883525 m² at 20.97134133099463 m. At 306 the 268.0826974853701 m² SMA strip on 04101100001000 is 1.2866736411894295 m deep. The lot stays eligible with the strip removed.

Three native USGS WA FEMAHQ 2018 D18 tiles passed pixel identity. Each required mask includes a 5 m buffer. Even granting every cell touched by a matching point-cloud envelope plus 10 m, the three remaining 277 layouts lack at least 459019/606850, 704961/1254362 and 2878530/3741821 cells. The 306 pair lacks all 2131604 cells. All 60 point-cloud results there are from OR Western D23, a different project. The 99% minimum is unreachable under #463, so PDAL was not run. No state substitute was used. Return, capacity, routes, steepness and exposure remain unknown. No claims, tiers or scoring were changed.

## Reproduction and limits

Run `node tests/rank64_replay.cjs --check`, `python -m pytest -q tests/test_rank64.py` and `node tests/rank64_browser.cjs` with Chrome and Playwright. The browser test exercises Keep, Pass and pin persistence at 390 and 1280 px. The extended suite includes Sweet Grass, Yellowstone Club, the WA control gate and the two-control state lidar gate.

The builder publishes from an external INLAND_WORK acquisition directory. The snapshot stages are triage, check_wa, others, catalog, local_checks, cluster, grant, expanded, roads277, then acquire and measure for each qualifying rank. Run publish last. Live inputs can change. The [source log](sources.json) records the service calls, three native proofs and 303,636,842 bytes under the 2 GiB budget. The disk guard ran before acquisitions. No shared tiles were deleted.
