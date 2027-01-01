# Summit road reach · 1 January 2027

[Phone cards](../../docs/snowrecon_us/ut100/index.html) · [Layout and boundary table](roads.md) · [Summit dossier](../../docs/snowrecon_us/discretion-ut/summit-CD-729.md) · [Unsent manual batch](../../docs/snowrecon_us/manual-batch/ut-nv.md)

**Held under Rule 10.** No current control or official boundary clearance. Three alternate Summit County layers supplied unique complete records for 48 of the 72 previously incomplete operating observations. No entity or mailing match. Nineteen Park City and five Deer Valley comparisons remain open. The 2024 nine-lot ranch group is historical. Building evidence conflicts on CD-729. CD-739 is improved and high value.

## Where the descent ends

**CD-728 + CD-729 · terrain_clears_held_rule10.** A 162.698974609375 m return ends 822.3593132917268 m from a mapped road. The two lots provide 557.3231560751433 m above the layout floor and 5.740051959113283 days. Both traces avoid sustained steep sections. The steep share is 3.4453223662200765%, longest section 120.21320343559644 m and exposure above the return 8,031 m².

All 12 steep reviews use the same CD-728 descent. Six include CD-729. The single CD-728 already supports that return with 3.023717937471954 days. Adding CD-729 increases capacity while preserving the single. The 219.72021484375 m return remains 2677.0779844412787 m from a road in the earlier evidence. No layout preserved that drop within 1,000 m. A road gap over 1,000 m has no discretion. Road proximity says nothing about winter rights, plowing or a traversable connection.

From the [prior contact ledger](../ut97/review.json), enumerate all 43 connected groups of one to three lots. Use shared edges only. One group disconnected after the state strip was clipped. The other 42 include all 26 earlier native checks and 16 further layouts. The earlier native window bounds, cell counts and elevation hashes reproduced exactly. Use the same USGS 1 m project for the other layouts with direct pixel equality. Recalculate the fit on each clipped footprint.

On the existing 3 m routing grid derived from those native cells, direct the private D8 links downhill within the 15–25° band. For each possible endpoint, select the highest reachable start, then shortest path. Apply the floor at the start. Test every endpoint against the nearest TIGER road, including intermediate cells. Choose the greatest drop within 1,000 m, breaking ties by road distance. If none starts above the floor within reach, show the closest qualifying endpoint or the longest diagnostic trace if none qualifies. The [ledger](review.json) retains the earlier route figures separately. Recheck cat ascent to the footprint high point with sustained steep cells masked, then compute capacity, exposure and gate margins for the selected route. Thirty layouts fail the terrain or road screen. No promotions or new claims.

## Other holds and coverage

* [Cache](../../docs/snowrecon_us/discretion-ut/cache-16-012-0001.md) remains unresolved. The [alternate comparison](cache.json) found all 20 incomplete run observations in state geometry. None provided a complete new comparison. The separate 23 incomplete area observations remain distinct.
* [Ruby 6510019](../../docs/snowrecon_us/discretion-nv/ruby-6510019.md) remains in steep review with unresolved control. The county HTTP 403 stands. Neither site was remeasured.
* [East Humboldt](east.json) remains pending_lidar_final. The 1 January 2027 TNM check returned the same three titles and no new 1 m product. Both layouts still lack 113,341 cells. No lidar downloaded for this check.
* [Nevada residuals](gaps.md) include 53 slivers below 100 m² and 60 larger gaps. A window residual smaller than a single 10 m cell is a sliver for triage only. This classification never removes land. Thirty larger gaps intersect windows with alternate layers already processed in [#657](../ut97/windows.md). Their remaining area has no identified coverage from those layers. The other 30 lack an alternate covering the window. No additional open geometry in the same-day source inventory, so no new S2-P run. All 60 remain open.

## Replay and checks

Use the [v20.97 environment](../ut97/README.md) with data/ut100 on PYTHONPATH. Start each acquisition stage with a new, empty .west/nv90 directory and create the ut100-scratch marker inside it. Never reuse an existing scratch directory. The finish script exports the stage results and disk log before deleting its marked scratch. Keep shared caches intact.

1. Run retry100.py and road100.py, then finish100.py summit. The historical Rule 10 hold applies throughout. Byte count and preflight logs are in [review-disk.json](review-disk.json).
2. Run sources100.py and cache100.py, then finish100.py cache. [Cache meter](cache-disk.json).
3. Run finish100.py east for the index only. [East Humboldt meter](east-disk.json).
4. Run tables100.py offline. Run data/s2p90/calibrate90.py, the scoped pytest suites and node tests/ut100_browser.cjs. The shared gates, tier and ranking are unchanged.
