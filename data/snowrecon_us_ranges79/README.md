# Eastern Oregon · four deeper range checks

[Phone cards](../../docs/snowrecon_us/ranges79/index.html) · [Exact lots, neighbours and layouts](../../docs/snowrecon_us/ranges79/cards.json) · [Results](summary.json)

**No new lead or discretion candidate.** We checked the next 40 uncited returns in each range after #572 and #578. Both public maps cover 145 entire routes. The other 15 reached 22 distinct parcel anchors. Private title remains unverified. Lower-ranked routes remain open.

| Range | Ranked returns | Checked | Wholly public | Parcel reviews | Anchors | Layouts | Native 1 m |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Wallowas | 4,319 | 40 | 33 | 7 | 8 | 5 | 0 |
| Elkhorns | 4,564 | 40 | 37 | 3 | 6 | 2 | 2 |
| Blue Mountains | 81 | 40 | 40 | 0 | 0 | 0 | 0 |
| Steens | 467 | 40 | 35 | 5 | 8 | 294 | 0 |

## What changed at the seams

The [406 re-reads](seams.json) used a 3.3 km source apron around each 12 km core for the 3 km analysis apron, with native USGS 1/3″ TIFF blocks mosaicked across tile edges. Every scheduled source returned data. In #572’s 375 incomplete windows, 292 cores became complete, 76 already had all 1,440,000 cells and seven still have gaps. All 31 partial cores from #578 remain partial. None lost cells. Core completeness does not imply complete apron coverage. The 71 empty outer cores in #578 were outside this retry.

The [change ledger](changes.jsonl.gz) retains both sides of each affected terminal, including 4,420 new terminals, 87 no longer selected after the replay and 170 with changed measurements or paths. Eastern Oregon gained 58 and lost two. The selected 160 remained unchanged. The [ranked archive](ranked.jsonl.gz) uses #572’s 1,800-column row-major path encoding. Each terminal belongs to one core. The 10 m search rewards connected 15–25° returns and uses the calibrated median ratio for ranking. Neither a mask clip nor a bottom-elevation test is applied. The county grouping follows #578, assigning Union to Wallowas and Grant to Elkhorns before Umatilla to Blue Mountains. This leaves 9,253 lower-ranked returns after 18 earlier checks and this round. All four ranges supplied 40 new checks, so the Cascades backup was unnecessary.

## Site decisions

The lot containing the base and any lot carrying at least half the line are anchors. Both the depth and width of public overlap must be at most 5 m per lot on **each** of PAD-US and BLM SMA. Subtract all mapped public geometry before the site fit. Eleven anchors stopped at boundary review. For the others, check every neighbour within 5 m, retaining common edge lengths separately from gaps. Connected combinations require a shared boundary and matching record, use at most five lots and keep the smaller subsets. Block numbers are county-local. The Wallowa and Baker services expose no ownership comparison field. These lots stay separate. Harney comparisons were in memory. Only block and class survive.

- **Wallowas** — Four eligible single lots returned five stations with r² 0.038643085874757475. The fifth had six with r² 0.06924722852408742. The 51 near-miss entries include the previous 33 (including Grant 273 and 296), six Wallowa remainders and 12 neighbouring footprints. A fit on a boundary hold cannot promote it. Wallowa 204905-6400 intersects mapped operating terrain and has 1634.0141475448918 m of public depth on each map. Its six affected routes sort last as “not a lead: resort or club land”. The overlap is parcel-level. It does not establish ownership or that the whole descent is in the ski area.
- **Steens** — [Every Harney fit](harney.json) has two qualifying GHCN SNOTEL stations and r² 1.0. This includes 15 intersected lots and all 294 eligible layouts (4 singles, 10 pairs, 30 triples, 71 fours and 179 fives). All are no_R0_floor, with zero floor near misses. The two-point line cannot meet the six-station minimum. The old mask played no part in this result.
- **Elkhorns** — Both Baker lots fit nine stations at r² 0.6731708719291203 and a floor of 1718.7315790730672 m. [Native proofs, routes and exposure](native.json) include both x41y497 products. NorthEastGaps D24 supplied every required cell. Malheur A22 contributed none. Both cat routes and returns avoid sustained steep cells. Both layouts miss return, snow-supported vertical and capacity, well beyond discretion.

| Baker lot | Required / missing cells | Return (m) | Shortfall (m) | Above floor (m) | Days | Road gap (m) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 08S38E04500 | 331649 / 0 | 70.881591796875 | 79.118408203125 | 31.065051786307777 | 0.24721203745561432 | 0 |
| 08S38E2600500 | 784116 / 0 | 92.4476318359375 | 57.5523681640625 | 1.9642217081827766 | 0.004820924556817052 | 0 |

The [handoff](handoff.json) includes access distances and outstanding checks. Road proximity establishes neither legal nor winter access. Operating terrain lies 20398.25957971318 m and 19640.97189428424 m away respectively. The latter triggers review. Neither distance clears resort affiliation, subdivision or title. Keep, Pass and pins are browser-local review choices.

## Reproduction

[Controls](controls.json) use the unchanged #576 module with M1 enabled. The Sweet Grass trio reproduced 2236.420707153126 m floor, 482.558837890625 m return and 804.4054647218741 m vertical with steep review. Yellowstone Club sorted last. Scanning 3,763 SnowRecon evidence files recovered the same 575 shortfall records as the shared census. No Oregon record matched. The 16 Washington matches were eight known-lot skips, four 10 m only and four pending lidar. Zero became M1. Raw classes remain separate. A single shortfall within 5 m can enter review only after the other gates and evidence checks.

Use the GIS environment, #572 and #578 scratch inputs and shared caches. The builder uses fresh scratch at /tmp/sr79a. The [meter](meter.json) records five terrain batches plus parcel and lidar reads. The largest batch was 561,276,231 bytes, below 2 GiB. Minimum observed free disk was 18,627,141,632 bytes. Only this run’s transient 10 m batch files were removed.

```sh
export PYTHONPATH=scripts:data/gate76d
python scripts/snowrecon_ranges79.py controls comparison plan batches rank
python scripts/snowrecon_ranges79.py land anchors rings catalog evidence native inventory publish
python -m pytest -q tests/test_ranges79.py tests/test_search_gate2.py data/gate76d/test_module.py
node tests/ranges79_browser.cjs
```
