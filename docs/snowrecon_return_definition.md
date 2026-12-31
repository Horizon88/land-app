# Continuous return decision • Japan and USA

The following calibration is historical. [CR-B](snowrecon_crb.md) now governs live cards in both countries.

## Calibration protocol fixed before measurement

Use the 48 positive and 56 negative controls from Run 82. Keep the connected-span baseline (D0), continuous descent (D1), descent with short breaks (D2) and graded tracks (D3) separate. Apply the unchanged 150 m median and 135 m lower-quartile thresholds. Record a single vertical miss within 5 m separately. Count only natural passes for calibration.

Start with D2 at 80% in band, 30 m maximum break and [10°,30°) allowed. The full comparison grid is the Cartesian product of 70%, 80%, 90% in band, 20, 30, 40 m maximum break and [10°,30°) or [12°,28°) allowed. Credit only downhill steps in [15°,25°). Never allow climbs. Limit heading changes to 45° per 30 m.

Recommend the starting variant only with ≥70% positive recall, negative rate no more than five percentage points above D0 and monotonicity under land addition. Otherwise take the qualifying variant with highest recall, fewest false positives, then highest share, shortest break and narrowest band. If none qualifies, propose D1 with an explicit warning about missed real pistes. This is a proposal only.

## Decision requested

Use D1 for the same **return measurement** in both countries, subject to review. Keep the existing eligibility rules until that decision. Do not use this experiment to screen out mapped runs automatically. D1 misses 39 of 48 easy and intermediate controls and also accepts 10 advanced or negative controls. A path that can be drawn through terrain does not establish a safe descent.

| Test | Positive out of 48 | Negative out of 56 |
|---|---:|---:|
| D0 connected patch | 0 | 1 |
| D1 continuous path | 9 | 10 |
| D2 default | 10 | 5 |

None of the 18 D2 settings reaches the required 34 positives. The strongest recall is 11/48. All 78 piste and farm geometries were replayed from Run 82. For the other 26 controls, even the entire measured relief is under 150 m. No monotone descent counting only some of that vertical can clear 150 m. The [ledger](snowrecon_return_definition.json) records these upper bounds separately. The grid was fixed in commit 2989de7e.

### Proposed precedence for Plot Swipe

1. Measure the longest continuous route inside the exact footprint on native lidar. On Japan DEM1A, give the MSR median and lower quartile. A change to the Japan eligibility rule would require 150 m and 135 m respectively. A single miss of at most 5 m is discretion only. Keep forest, road, snow, resort, title and other independent decisions separate.
2. Where only an exact-layout lidar profile exists, show its longest qualifying section and mark it as a lower bound. A short stored route cannot rule out all other descents. Both D1 and D2 stay pending below 150 m on stored profiles. At or above 150 m the separate single-profile lower-bound label carries no resampling or p25 claim. Keep unmeasured layouts pending. V2 and coarser GSI estimates remain context. Never use an entire connected span or a graded alignment for natural continuous credit.
3. Retain D0 for terrain context and D3 as a separate construction option. Preserve previously measured routes when land is added. Apply steep-terrain review when the mapped cat and a return avoid every sustained steep cell. Check winter rights and avalanche exposure independently.

## Why 赤井川 and B3-06 differ today

[R93-1a6410910877](snowrecon_return_definition.html#R93-1a6410910877) stays conditional on G02-22. Its Japan gate measures a connected patch at 185.74 m median and 185.41 m p25. On the 3 m reference grid, walking the patch from its high point to its low point requires at least **30.13 m of cumulative climbing**. The largest single uphill stretch on that minimum-ascent crossing is 4.13 m. The patch can span a saddle.

The existing score uses a different line. Its published 147.76 m downhill route has only **56.75 m** continuously in band, worth 1.4/15. Replaying the patch descent on the Run 133 outline also gives 56.75 m, with 147.31 m total drop. Keeping that exact score route would miss 150 m. Searching the whole footprint instead finds **178.36 m D1** and **163.79 m D2** medians. These are different paths. D1 can turn tightly. D2 restricts turns and credits no break vertical. The D2 line is a more useful field-inspection target here, although it misses the calibration target across resorts.

B3-06 has no historical exact-layout lidar gate verdict. The current fallback uses its 34.7 m V2 continuous section, below 150 m, despite 56.9 m routed drop and a 294 m connected span. This explains the existing hold. The [list preview](../data/snowrecon_return_definition_effect.csv) is a separate return-only comparison. It changes no live lane or score.

## Interpreting the maps

The path graph uses 12 exact 10 m moves on a UTM lattice spaced every 2 m. Elevations are bilinearly sampled from each of 16 DEM1A grids (2–5 m, four origins). D1 maximizes strictly downhill vertical on that discrete graph. D2 tracks direction, time since turning, consecutive off-band steps and the cumulative in-band share. At most one turn of up to 45° is allowed per three steps. Each step must descend by its endpoint elevations. These are sampled chords, with no guarantee about sub-step roughness. Maps show the 3 m reference phase. An MSR median generally has no single corresponding path.

Nested options share the same elevation grid. An optimum on a superset proves the same optimum on any subset containing its full path. All other subsets are searched again. A 3 m single-grid test of neighbouring lots is a survey only. Whole-lot overlap records give area in m², percentage and maximum inscribed diameter in metres. Public edges up to 5 m remain visible. Protected land can require review or ski-through permission. Parcel identity and grouping await private title checks.

The US profile comparison reconstructs horizontal step lengths from the measured grid, verifies total length and vertical against the audit and samples at complete 10 m intervals. D2 compares successive 30 m chords on those profiles. A stored US route is insufficient to infer a D0 patch. The Sweet Grass benchmark remains all three lots together, with 480.45 m D1 on the surveyed profile. Base + East is the existing recommended layout. Its polyline matches the archived Base profile exactly. The profile supplies 440.54 m D1. This survey makes no new US lead or title finding.

No full DEM1A or DEM5A surface covers 上砂川 or 幌加内. DEM5B and DEM5C also fall short. Only the coarser GSI DEM at zoom 14 covers each footprint completely. Those estimates confer no eligibility. 幌加内's lot number remains unknown. For 枝幸 the matching archive is 01514. The search outline is only a partial intersection with the large lot. It cannot establish the whole lot's eligibility.

### North44 search windows

All 15 north44 outlines are sampling windows. Their strip edges are survey boundaries. No window supplies a cadastral return verdict. The list comparison leaves all 15 pending, including N44-03 and N44-12, which sample the same 歌登大曲 1541-1 lot.

- N44-10 measures the search window only. The whole 歌登毛登別 1548-1 polygon in the archive covers 1,068.2200657145698 ha in this projection. Its separate land screen records 131,114.59532054706 m² of farm overlap (1.227411837024798%, maximum width 90.47599914582057 m). That restriction holds all 46 tested land combinations. Whole-lot return is unmeasured. The window's 179.72 m D1 cannot establish a lot result.
- N44-04 is a search area, lot boundaries unknown. Its coarse estimate describes only the search window. N44-02 and N44-07 likewise have no mapped lot.
