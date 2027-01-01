# Utah · four anchors · 1 January 2027

[Phone cards](../../docs/snowrecon_us/ut114/index.html) · [30 stop searches](ledger.md) · [All 1,111 incoming rows](queue.json)

## Wasatch · 00-0009-9692 and the recurring return

**One terrain discretion review. Rule 10 unresolved blocks lead status.** No new pass, discretion award, tier change or decision. Cache and Summit remain frozen.

1. **Rule 10 unresolved.** The [operating map](map.json) places the nearest area, run and lift respectively 15805.050515514165, 11958.533968031485 and 17214.725522420227 m from the original layouts. The [Utah boundary layer](areas.json) places Deer Valley 20868.25371643757 m from the selected Wasatch footprints. No mapped contact. OpenSkiMap triggers further work only. The [public ski permit index](permit.json) returned zero polygons in the 60 km search box. Utah coverage is unconfirmed. The [catalog hits](catalog.json) for permit terms included project points and trail services, with no verified local USFS permit boundary. The forest project index previously returned 403 and was not retried.
2. **Control unknown.** [108 historical parcels](operations.json) intersect mapped operating runs within the 25 km search. None of the 30 candidate keys returned a usable entity and full mailing tuple. Zero comparisons could be completed. The process stopped before retrieving unnecessary reference identities. Neither a missing match nor missing permit geometry clears the row.
3. **Start above own floor.** [Exact checklist and station IDs](row.json) give 2537.547607421875 − 2398.1755785492674 = **139.37202887260764 m**, 24 stations, r² 0.44351084736154756. The 149.646240234375 m return is 0.353759765625 m short, versus the earlier 0.350341796875 m short. The stop is 147.90903044181556 m from a mapped road.
4. **Block unverified.** The SGID keyless polygon shares 24.10139526260382 m with 00-0003-2610 and 0 m with the anchor. LIR returned one mutual 99% match for the anchor and two for the external shape. A single usable-looking key among two shapes cannot establish a unique join. The county viewer timed out connecting. The [original contact sweep](../ut113/ring.json) and [block table](../ut113/blocks.json) still show no positive anchor edge. No evaluator label assigned. Rule 7 clearance remains unknown. Existing travel figures are retained.

### Planning documents

[Public page attempts](pages.json) and [county site](county.json) include a reachable homepage, connection errors and HTTP 522 for Planning. The sitemap and meeting agenda index also returned 522. The following [individual ArcGIS exhibit checks](plans.json) cover searchable content and metadata only. No candidate ID appeared. No authoritative resort master-plan boundary was recovered.

|Document|Evidence|
|---|---|
|Heber Valley Master Plan|No tested resort or permit term in application data|
|Wasatch County General Plan Update|Jordanelle mention|
|US-40 Corridor Study|Mayflower and Jordanelle mentions|

## Diversified queue

Take one smallest-gap key per historical anchor, sort each round by gap then key, repeat until 30. Four anchors exhaust the available diversity. No keys repeated from [#711](../ut113/queue.json). **2,570,628 layout endpoints**, 30 replays, **1,081 queued**. Layouts on a common return do not represent independent sites.

|Anchor|Done|Finding|
|---|---:|---|
|[Wasatch 00-0009-9692](00-0009-9692-stops.json)|14|The same 0.353759765625 m miss and unresolved block|
|[Weber 230070012](230070012-stops.json)|1|230070012 + 230070013 · **discretion review · 2.58 m short** (exact gap 2.576416015625 m). Rule 10 unresolved. Return 147.423583984375 m at 876.0648619397214 m. Start 59.75799566134856 m above the floor. Both lots flagged built, anchor high total.|
|[Weber 230790001](230790001-stops.json)|13|81.56494140625 m, 68.43505859375 m short. Mixed holdings.|
|[Morgan 00-0000-2111](00-0000-2111-stops.json)|2|59 supported stops per layout. Best within reach 165.801025390625 m at 237.3596449797468 m. Vertical still fails.|

Morgan's 196.0751953125 m longest descent ends 1180.049865190947 m from a road. The closest 155.479736328125 m alternative starts at 2226.083251953125 m, below 2260.161513643619 m. The prior gate measured 141.75450198138105 m of vertical, 8.245498018618946 m short. Even the [native maximum](native.json) gives only 142.08824221575605 m, 7.911757784243946 m short. Neither qualifies for discretion. The high pixel is an upper bound only.

### Neighbours, identity and limits

- [Weber pair](230070012-block.json) shares 929.1613167531503 m and a complete entity and mailing tuple. [13 external observations](230070012-ring.json) include eight matching directed edges to [five additional parcels](230070012-add.json). 230070009 remains unknown. Both originals differ from the five established Weber exclusions. Indirect resort control remains unverified. No award.
- [Second Weber group](230790001-block.json) has no matching internal edge. [External edges](230790001-ring.json) include [eight matching additions](230790001-add.json) to individual lots. They cannot establish one common holding across mixed originals. Block codes are local to each group. All extension footprints remain unmeasured under the 30-replay cap.
- [Morgan](00-0000-2111-block.json) has no verified complete tuple in the alternate county layer. [Sixteen external observations](00-0000-2111-ring.json) include eight positive edges with unknown identity. The earlier county 403 was respected. No terrain-clear layout triggered a new package.
- Each anchor has grid, lot, block and stop files. USGS 1 m windows were checked for native identity and missing cells. #668 applied separately to original parcels and sources. For 210170001 the 14.900866412619905 m wide PAD-US overlap was trimmed while the 1.4200092667194806 m SMA strip did not independently require removal. The remainder is retained. No union is reported as a site.
- #689 uses a 3 m bilinear grid and per-footprint R0. No bottom-floor clip. All best in-range starts here meet their floors. Prior clearance and sustained steep lengths describe earlier routes. Current avalanche exposure, title, winter service and access rights remain unknown. Seven travel fields use the [exact historical layout keys](../snowrecon_us_blocks_ut_nv_id/travel.json). Assessment density comparisons remain unavailable.

## Reproduction

Use the [previous environment](../ut113/README.md) plus data/ut114 on PYTHONPATH. Start a fresh .west/nv90 marked ut114-scratch. Run first114, plans114, site114, land114 and row114 before the batch. Pass the four anchor IDs to grid114, run114, block114 and edges114. Run add114 separately for each Weber anchor, then areas114 and steep114. Run the original calibration and MT96 replay. report114.py finish exports the [meter](disk.json) and removes marked scratch only. Tests use pytest and node tests/ut114_browser.cjs. M1 on, M1b and #411 off. No shared module, Japan or workflow changes.
