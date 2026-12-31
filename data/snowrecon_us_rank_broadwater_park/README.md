# Broadwater and Park forest edges

These are comparisons on existing Plot Swipe cards. All four selected pairs already appear in the #313 owner-block deck. No new leads, claims, tiers or scores.

| Rank | Adjoining lots | Connected comparisons | Parent → selected return, m (same #406 floor and method) | Finding |
|---|---:|---:|---|---|
| 7 | 7 | 31 | 224.048095703125 → 224.048095703125 | Add 43159406101010000 for the higher of two reachable forest edges. The longer-return #414 eastern pair does not touch forest. |
| 8 | 7 | 8 | 175.72119140625 → 175.72119140625 | Add 06025613101010000 for the higher edge and a connected road link. The parent is improved property. |
| 9 | 9 | 17 | 279.190673828125 → 279.190673828125 | Keep the pair. Its western lot alone also clears terrain at lower capacity. |
| 24 (reserve) | 8 | 8 | 196.081298828125 → 196.081298828125 | Add 43169530101010000 to reach forest. |

## Evidence

Each site's `before` in [comparison.json](comparison.json) records the gaps. The contact ledger uses Montana DNRC parcel equality in memory, with the ranch classification from the parent diligence records and #466 for rank 9. Exact lengths and depths use the local UTM projection. A point cannot connect a block. The graph uses direct eligible neighbours and considers connected subsets including at least one parent lot, up to five lots. The 61 prior comparisons plus three more rank 9 subsets all have exact keys at the parent floor in #406. [Park variants](park-variants.json) also inventories the wider #406/#416 sets, including lots beyond this ring.

The selection retains the full parent, requires both route checks and a mapped road link, preserves return, and prefers the fewest lots reaching a forest edge, then the highest edge cell, return and capacity. Four and five lots are reserves. Shorter subsets remain visible. An improvement means edge or road access in this comparison. It does not imply more return, a new pass, legal access or winter plowing.

Only the missing forest-edge cells were sampled. The PAD-US USFS and Montana state polygons are removed before testing private 1 m cell centres within 5 m of the forest. Six buffered USGS windows are complete. Lot 49025808401010000 approaches within 4.914022322925131 m but has no qualifying cell centre. See [sources](sources.json) for the window and disk logs. The high cell is a geographic test. The mapped route on the whole layout need not reach that exact cell.

Return, steep runs and gate margins come from existing exact footprints. #406 supplies the common comparison series. The #313 published pair, #414 Broadwater replay and #466 common window are separate observations with different sampling windows and sometimes different floors. For rank 9 the published pair has 278.48876953125 m return versus 279.190673828125 m in #406. The western single has 263.109375 m in #466 versus 279.190673828125 m in #406. No averaging or substitution. Published exposure uses #453/#460 on the matching footprint. It is not a hazard rating.

[Handoff](handoff.json) identifies additions relative to each parent. Unknowns are unverified in this comparison. Existing diligence and resort screens remain authoritative.

## Replay

From the repository root with Playwright and Python dependencies installed, run

```sh
mkdir -p .west/r51
node scripts/rank_broadwater_park.cjs > .west/r51/ranks
node scripts/rank_broadwater_park.cjs --verify
python scripts/snowrecon_rank_broadwater_park.py contacts boundary publish
python -m pytest -q tests/test_rank_broadwater_park.py tests/test_broadwater5.py tests/test_snowrecon_sweetgrass.py tests/test_exposure.py tests/test_rule10_us34.py
node --test tests/test_snowrecon_land_status.js
node tests/rank_broadwater_park_browser.cjs
```
