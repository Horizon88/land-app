# Montana and Cascades national forest edges · 1 January 2027

No new pass, promotion or claim. [Phone review](index.html) · [Counts and coverage](summary.json) · [Prior work](citations.json).

## Montana

[Re-ranking](ranking.json) uses #668's strip hashes. The prior 20 stay visible. Rank 1's five-station extrapolation is absent from the ranking key. All remaining products reproduce the original order using only each high corner's provisional fit and private area. For the benchmark, the west lot 40111707101010000 has a 0.9009776540697114 m cell gap and appears with 40111708101010000 and 40111705101010000 in the ranking citation. Its provisional five-station fit cannot replace the trio's actual floor.

[Twenty batches](batches.json) cover ranks 21–520. The final three have zero coarse hits. 5,456 blocks remain unevaluated. [Alternatives](layouts.json) include 1,495 distinct layouts, 933 coarse screens and seven USGS measurements. There are 559 boundary holds, 28 near fits and one fragmented trio at rank 200. None of its three pieces contains all three lots. [Neighbours](neighbours.json) give shared lengths, gaps, overlap and comparison outcomes. [Layers](boundary.json) give widths and depths. [Operating checks](land.json) include 286 built and 92 high-value flags across 1,195 lots. The name, mailing and operating reference comparisons stayed in memory. The IRS signal is an exact normalized match only. Nonmatches cannot clear control.

### Rank 96 · steep terrain review

06060203301010000 + 06060204101010000 + 06060209101010000. The corner and first pair have maximum coarse drops of 224.4461669921875 m and 213.2158203125 m but no qualifying upper start. Only this trio of the five alternatives clears both coarse tests. All five share seven stations, r² 0.6585592927453803 and a 1946.9524480597918 m floor. The native return is 241.3802490234375 m and height above floor is 237.90912420583322 m. Sweet Grass offers 482.558837890625 m and 804.4054647218741 m. The mapped road touches this holding but the return base is 1215.5848864151455 m away. The trio offers the upper-to-lower shape with a substantially shorter return and unresolved base access.

Both mapped routes avoid sustained steep terrain. 2.0014492179318077% exceeds 35° and the longest section is 123.03657992645934 m. The D8 upslope screen finds 1,938 m² above the return, with a maximum slope of 36.61968994140625°. This is an exposure warning. It provides no avalanche clearance.

[Land checks](handoff.json) show three historical status records with patent indicators and no mapped acquisition hit. Recorded type, deed and exchange restrictions, winter access, availability and indirect resort control remain unresolved. The conservation layers cover 0.2909041870000453% (NCED), 0.29090416904621536% (PAD) and 0.00047057860017648965% (state). Terms unresolved. No sampled listing within 250 m. No building, high-value, subdivision or operating match flagged. Straight-line distances in km are 11.2 to an airstrip, 30.3 to a public airport, 30.3 to airline service, 451.6 to a major airport, 23.7 to town, 23.7 to a city of 50k and 211.3 to a city of 100k.

The other six fail. Four return 131.9296875 m and lack capacity. The 151.7353515625 m return has only 96.9975864023927 m above floor and 1.291575380423091 capacity. The 222.078857421875 m return has 1.2517390811549254 capacity against 3. Capacity has no discretion.

## Cascades

[OR](OR-strips.json) and [WA](WA-strips.json) use PAD-US 4.0 fee boundaries. Split administrative names cover all nine forests. The 1,012 m query on a simplified line overfetches for the exact 1,000 m test. Whole features stay separate. Inventory hashes cover returned object IDs. County keys combine TIGER code and feature ID. Shared statewide WA exports contain county parcel geometry only. The comparison field must be available for grouping. King is contact_only. Coos and Curry remain unresolved without a verified county service. Coverage means all returned IDs reconciled, subject to publisher omissions and vintages.

31 counties yielded 134,122 strip features. Removing public areas left 125,237. The 12 m proximity screen includes a cell fringe. [OR terrain](OR-corners.json) and [WA terrain](WA-corners.json) retain all 23,123 screened features, including 1,072 without a resolved cell. 8,875 have at least five stations, including 828 without a usable provisional slope. [Blocks](west-blocks.json) retain 8,047 ranked corners across 7,717 components. 429 contact-only, 5,818 unverified, 315 government and 258 cited components are outside the new private ranking. 897 remain. Parcel fragments sharing a tax identifier remain distinct geometry features. No unverified or cross-county grouping.

[Twenty blocks](west-neighbours.json) yield [154 alternatives](west-layouts.json). Per-source [width and depth](west-boundary.json) use original lots. Four multipart combinations at rank 13 were screened on the piece with every member present. All fall short. Two rank 20 layouts intersect mapped ski terrain and sort last. OpenSkiMap operating polygons and the runs and lifts of point-only areas use the pinned rank66 inventory, including both sides of the Cascades. [Distances](west-operating.json) and [class flags](west-classes.json) cannot clear indirect control. The other 133 boundary holds, ten short screens, two near fits, six native failures and one unresolved native window are separate outcomes.

All six Skagit measurements return 76.24072265625 m, 73.75927734375 m short. Snohomish rank 18 has 979,812 missing cells in Western North 2016. [Header checks](west-products.json) record the rejected Glacier Peak 2014 x spacing of 1.0000000000000233 m. The strict reader requires exactly 1 m. No resampling or alternate gate. WA DNR's prior 403 stands. No DOGAMI substitution or uncontrolled project. Lewis, Pierce and 22 Oregon pending_lidar_final cases are carried forward. King, Klickitat, the Deschutes pair, ranks 384 and 459, Jackson and Clearwater are citations.

## Replay

Run the scripts from the repository root with the established SnowRecon cache. The following names omit the snowrecon_ prefix and .py suffix.

1. remainder104 rerank prepare, then remainder104 N and batch104 N for each consecutive 25-block batch. Stop at three zero batches. The coarse threshold is 150 divided by the calibration p90, 161.17188752764642 m. Every upper test uses the pinned flood. Only the layout's own qualified fit proceeds. Use close104 combine screen jobs measure and report104 citations report trim.
2. west104 STATE forests agency for OR and WA, then west104 CODE collect and strip104 STATE peakSTATE. Each county and tile has its own meter. The masks are PAD fee, BLM SMA and TIGER tribal. Overlaps no wider or deeper than 5 m remain intact on each source. Larger overlaps are subtracted for ranking and held at final review. Never buffer across a gap.
3. cascades104 rank, review104, then cascades104 rank rings, review104 and cascades104 operating. The second ranking removes government classes. layouts104 layouts evaluate runs the header check and native replay. release104 release logs clean packages results. No shared module, tier or claim changes.
4. [Request ledger](requests.json) records hashes, byte reservations and disk guards. [Scratch removal](disk.json) covers this lane only. The source cache is retained. Review controls use #666 and #669 from the local git history.
