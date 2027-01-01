# Return stops on prior native grids

[Phone cards](../../docs/snowrecon_us/stops110/index.html) · [Source records and exclusions](population.json) · [Control runs](controls.json) · [Meter](disk.json)

No new layout reached 150 m. The nine Wyoming replays contain 186,545 distinct endpoints counted per layout. None reaches the threshold even before a road or floor restriction. No new Rule 7 package is due. These results apply only to the reviewed footprints.

| Region | Measured records | Excluded | Outside bands | Replayed |
|---|---:|---:|---:|---:|
| Wyoming | 62 | 22 | 31 | 9 |
| Nevada | 13 | 13 | 0 | 0 |
| Eastern Oregon | 6 | 0 | 6 | 0 |
| Oregon Cascades | 15 | 0 | 15 | 0 |

## Population

The key is source PR plus layout ID. Survey variants count separately. The ledger also keeps unmeasured rows from the terrain queues with their original statuses. Those rows are outside the table. Eligibility uses unrounded return from 120 through 150 m, a return of at least 150 m with only road failing at up to 2,500 m, or vertical above floor or relief within 20 m of 150 m. The Cascade layout 41035-R-3707-00000-03500-000 has a 238.57421875 m return, but its vertical is 129.78273260180595 m and capacity also misses.

- Wyoming sources are #549, #591, #595, #615, #623, #638, #667 and #674. Carbon and Absaroka repeat assessments in #603 and #647 refer back to the original measurements. The 16 Carbon survey variants and four #674 layouts have five stations. The [259-layout snow register](../snowrecon_us_wy107/register.json) and #688 sensitivity stay separate. The two measured #549 resort exclusions remain last.
- Nevada's 13 #674 Elko measurements remain ownership_unverified. Other builders' Nevada studies are outside this PR series.
- Eastern Oregon uses #623, including both #587 measurements, with #638 citations separate. The Oregon Cascades use #647. The 22 #654 retries remain pending lidar. Older cited terrain, coarse screens, Washington windows and repeated citations supply no additional native runs here.

## Replay

The source layouts retain their neighbour and grouping checks from #549 rings, #595, #623 and #638 land ledgers and #667 neighbours and options. No adjoining parcel was added. For each measured set the evidence lists all proper subsets and whether shared edges connect them. A point cannot join lots. On one fixed grid every path in a subset is also present in the union before any floor test. Thus the union maximum bounds every connected subset, regardless of its floor. These bounds are not separate measurements.

Use the historical USGS 1 m window, verify native pixels, then reproduce the original 3 m route grid and own-footprint R0. Recheck each public layer independently via #668. Keep overlaps up to 5 m in both width and depth and trim only larger intersections. #549 had zero overlap. Historical and retained computations share a grid digest and fit. The historical maxima exactly reproduce the source returns. The retained footprint for 15780440000400 improves from 30.38330078125 to 31.157958984375 m. No maximum decreases.

The search loads the pure #689 functions at 10f52814, keeps the highest reachable start for every downhill stop and tests mapped distance separately. No mask clipping or bottom floor test applies. On 28191510000900 the best stop loses 130.243408203125 m, short by 19.756591796875 m, at a mapped distance of 667.9503141655952 m. Earlier capacity was 2.0396153824709145 days and development was flagged. No discretion applies. Mapped proximity establishes neither a private route nor a legal right. Winter access, title, sale, indirect control and avalanche review remain unresolved. Prior steepness is displayed as a warning. No tier, claim or scoring change.

## Reproduction

With the pinned Git object, prior Wyoming private union and shared calibration caches available, run
`python scripts/snowrecon_stops110.py acquire layers controls more more_layers historical_union first replay publish`.
The data stages require network access. Offline checks use `python -m pytest tests/test_stops110.py` and `node tests/stops110_browser.cjs`. The Sweet Grass and Gallatin controls are separate from the nine replays. S2 and S2-P retain M1 review and M1b stays off.
