# Boundary replay and Idaho forest corners · 1 January 2027

[Cards](../../docs/snowrecon_us/id105/index.html) · [Comparison](diff.json) · [Summit dossier](../../docs/snowrecon_us/discretion-ut/summit-CD-729.md)

**No new lead.** Summit CD-729 + CD-738 + CD-739 meets the physical gates with a 189.287109375 m native return. Rule 10 remains unresolved. CD-728 + CD-729 is unchanged, including #664’s 24 outstanding comparisons.

## Replay

The [fixture](test_fixture105.py) ran first. The lane uses the v21.05 fallback matching #668 at c5c1d9d3, which was unmerged at the base. Each source intersects the original lot. Depth alone governs removal. Width is diagnostic. PAD-US fee, BLM SMA and applicable state and tribal layers stay separate. Neutral strips remain in both the terrain mask and edge graph. Only deeper overlaps require surveys. Adjacent features use the same county geometry export. Four Nevada SMA gaps above 0.1 m² are itemized under uncovered_m2. All four have independent PAD depths above 2 km.

| Scope | Distinct rows | Survey only | Resort or club | Other |
|---|---:|---:|---:|---|
| Idaho #669 | 179 | 131 | 48 | 172 genuine deep overlaps include 41 exclusions. Seven other exclusions retained. |
| Utah #612 #619 #641 #649 #657 #659 | 23 | 10 | 8 | Four native checks and one upper-terrain miss |
| Nevada #627 #634 | 137 | 135 | 0 | One native check and one point contact |

The 339 rows preserve 340 observations. The two Summit observations share one result. #627 had no applicable hold. The [#669 evidence](../id102/review.json) supplies the original lot checks and operating-run matches. All 104 Idaho features reproduced their depths exactly. The 48 Clearwater exclusions sort last, after Utah exclusions. Prior results outside the replay remain in their original ledgers.

Three Cache layouts from [#612](../ut85/review.json) returned 117.7586669921875 m each, 32.2413330078125 m short. The fourth reached only 140.943359375 m in the upper screen. All retain unresolved operating control and assessment flags. Elko 7070007 retains PAD 0.9092423688202118 m and SMA 0.9172951025607126 m. Its 236.508544921875 m native return meets the target but the 1611.8865792211436 m road gap misses by 611.8865792211436 m. The 7530023 + 8100030 pair shares zero metres of edge. The [#634 checks](../nv91/review.json) remain in force. No blocked assessor retry. Rule 7 items without evidence remain unknown. All distances are straight-line km. No terrain success overrides land status.

## Gaps

[Public sources](sources.json) returned no complete open parcel geometry for Butte or Lemhi. The statewide parcel layer returned zero in both counties. The alternate catalog had no matching county layer. The Butte search result was survey points. [Lemhi’s earlier subset](../../docs/snowrecon_us/id95/sources.json) has only 192 features. No private parcel conclusion follows from a land-manager mask.

[Window ledger](windows.json) reconciles all 317 pending features from #669. Clark (27) and Custer (7) were reserved for UsaC. Of 283 filled footprints, 188 had their highest cell farther than 5 m from forest, 95 met it and 28 had at least five stations. [Block checks](blocks.json) use county feature IDs, with 436 neighbour observations and one connected addition. Every 1–3 lot option anchored at a retained corner is represented. Nineteen require surveys. All ten remaining 1/3″ diagnostics missed the shortlist, best 103.403076171875 m. Five lack parcel keys and four lack verified ownership. None reached native screening. Improvement values and totals of at least $1 million trigger flags where available. Operating-map distance cannot clear control. No registry lookup or personal comparison data saved.

## Reproduction

Use the [#669 environment](../id102/README.md) with data/id102 and data/id105 on PYTHONPATH. In a clean private worktree initialize an empty .west/nv90 with marker id105-scratch. Run the fixture and data/s2p90/calibrate90.py into .west/cal105, then idaho105, west105, diff105, open105, gaps105, corners105 and finish105 in order. Run finish105.py finish to export the [meter](disk.json) and delete marked scratch. Live service data can change. Retain shared tiles. Offline checks use PYTHONPATH=scripts python -m pytest -q data/id105 data/id102 and node tests/id105_browser.cjs with Playwright and Chrome. Both gate modules, tiers, scoring and claims are unchanged.
