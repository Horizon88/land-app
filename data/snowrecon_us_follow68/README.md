# Western additions and Anchorage snow fits · 31 December 2026

[Eight pinned ranks](replay.json) · [Source checks](ladder.json) · [Alaska fits](alaska.json) · [Disk and transfer log](run.json)

No new lead. No changes to scoring, terrain tiers or claims. The new measurements cover the 41 four- and five-lot reserves from [#532](../snowrecon_us_close66/README.md). The tables retain the exact smaller layouts for comparison. Each entry has its own clipped centroid, 60 km GHCN fit and seven travel distances in km. Where a floor qualifies, the entry includes the route checks, road gap, accessible capacity, steep share, longest steep stretch and D8 exposure above the return.

## Layouts

| Rank | Connected options | New measurements | Result |
| --- | ---: | ---: | --- |
| [356](356.json) | 42 | 25 | All 42 returns are 145.732666015625 m. The sole miss is 4.267333984375 m. Discretion only. |
| [370](370.json) | 35 | 16 | MT-U19's best 15–25° return is 144.5655517578125 m. The 5.4344482421875 m shortfall exceeds discretion by 0.4344482421875 m. |
| [396](396.json) | 3 | 0 | MT-U08 has no qualifying addition. Only the original single retains a floor. |

[Weber](block356.json) has 17 neighbours. The county comparison against [#515](https://github.com/Horizon88/land-app/pull/515) and [#524](https://github.com/Horizon88/land-app/pull/524) found different normalized records and different mailing units. Of 230110005, 230110010 and 230110030, only 230110010 touches 230110017. The shared edge is 0 m and overlap is 0 m². The two ranks cannot form one block. The single remains the smallest option. Adding 230110007, 230110023, 230110026 and 230110032 raises modeled capacity to 21.001807534392817 days without improving the return. The 19- and 20-station fits give 2184.1031530235027 and 2180.0187981481513 m respectively. Lot 230110018 remains under boundary review at 6.369906775419447 m PAD-US width and 7.062816788204136 m BLM SMA width.

[MT-U19](block370.json) has seven neighbours. The original pair still has the longest return with the fewest lots. All layouts use six stations, r² 0.5660574679814926 and a 1608.4416198093156 m floor. Adding a high corner cannot cure the return miss. Lot 13127429101010000 remains under boundary review at 10.7351879589427 m PAD-US width.

[MT-U08](block396.json) has ten neighbours. Lot 13117733101030000 fits six stations, r² 0.5660574679814926 and a 1608.4416198093156 m floor. It has 0 m supported vertical, 0 skiable acres above the floor and 0 days. Lot 13117733101040000 alone and the pair each have seven stations and r² 0.3415782766857998. Both lack a floor, so neither has a capacity measurement. The additional same-block neighbour 13107404101010000 has a 9.587860475721136 m PAD-US overlap and stays under boundary review.

The in-memory UGRC, Weber and DNRC checks matched #532's geometry and block partition. Its [contact and width evidence](../snowrecon_us_close66/356.json), [Montana reference](../snowrecon_us_close66/reference.json), [operating footprints](../snowrecon_us_close66/maps.json) and [building and value flags](../snowrecon_us_close66/flags.json) still apply. Weber retains both warnings. No layout reached all gates, so no new IRS check was triggered. Resort affiliation remains unresolved. Title, easement restrictions, legal and winter access and sale status remain unknown.

## Rank 389

The [catalogue response summary](source389.json) covers the union of all 102 eligible layouts plus a 0.005° buffer. Each layout's floor was replayed. The exact result is **no_1m_source (exact)**.

| Source | Evidence | Decision |
| --- | --- | --- |
| USGS native 1 m | 0 DEM tiles | No pixel available for comparison |
| Montana Powell 2019 QL2 | 77 index entries. Return errors −0.38330078125 and +0.935302734375 m on the [two independent project controls](../snowrecon_us_rank_mt61/deerlodge.json) | Second error exceeds 0.5 m. Zero cells admitted |
| Montana Phase 6 | 37 USGS point clouds. State inventory in progress with no published DEM | No validated 1 m surface |

No 10 m fallback. Reopen when a native DEM appears or two independent controls qualify the same state project.

## Anchorage and replay

All four ranked centroids remain AK-0 unverified. Rank 484 has a different seven-station set and r² 0.00024442792459404415. Ranks 460, 491 and 520 have r² 0.33872380773015465. Only the 37 eligible GHCN records were used. No Alaska grid was acquired.

Run node scripts/rank68.cjs to verify the b9b95575 replay. Use #532's Python paths and SG_WORK directory, with a fresh sibling follow68 directory. Run blocks68.py and source68.py, then measure68.py separately for 356 and 370, then publish68.py. The 1 m grids must match #532's digests. Exact smaller layouts reuse those verified measurements after refitting. The offline tests are test_follow68.py, tests/follow68_controls.cjs and tests/follow68_browser.cjs. The latter checks Keep, Pass and saved pins at 390 and 1280 px.
