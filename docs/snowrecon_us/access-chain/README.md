# Getting in · 30 December 2026

[Open the Broadwater comparison](../../index.html?plot=MT-24AF4791F228FF97#snowrecon-swan-bigbelt) · [Agency checks](sources.json) · [Unsent county packets](../../snowrecon_records_requests/)

All 14 original approaches and four Broadwater alternatives cross mapped private land outside the site. Every route also has at least one gap or unresolved classification. **No continuous public right or new plowing assignment was established.** No terrain result, tier, title, sale, resort or service verdict changed.

| Scope | Legal access unresolved before → after | Winter unresolved before → after |
|---|---:|---:|
| Original sites | 14 → 14 | 14 → 14 |
| Additional layout comparisons | 4 → 4 | 4 → 4 |

The original approaches have 85 winter-unknown segments out of 96. The 17 distinct approach records have 107 out of 121. The county-wide baseline from #403 and #413 stays at **785 of 878**, with 92 plow assignments and one seasonal closure. Nine original sites depend on unverified grants. Five lack demonstrated public access. Sweet Grass is excluded while #404 remains open. The separate #406 Meagher alternative awaits its lane's merge. The original Meagher site is included.

## What changes with the Broadwater alternative

Adding 43169521302010000 to [MT-24AF4791F228FF97](MT-24AF4791F228FF97.json) changes the recorded approach from 11,023.25 m to 9,060.83 m. The [two-lot approach](BW-B64E0BEE082D5CC7.json) crosses six other mapped private lots over 6,830.88 m, down from seven over 8,792.88 m. Another 4.03 m remains unclassified. MLRS MTMT106001671 is a highway case footprint. Request its exhibit and the county acceptance record before relying on access.

The [Boundary approach](FSE-359-ID-F3218DECFD50891F.json) intersects the mapped road case IDID105875426 and Forest Service easement IDID106063468. The [Shoshone approach](OBW-ID-57F3A293C906B987.json) reaches Mineral County, Montana, and touches Forest Service easement records and Idaho easement features. Neither map establishes eligible users or route continuity. The Missoula approach also crosses Ravalli County. Each county gets one draft with its own intervals, including shared boundary intervals. No requests were sent.

## Reading a chain

Each card links to its own ordered access_chain record. The route key selects the existing due diligence file or access-only companion. Distances run from the outer road endpoint toward the plot. That endpoint can be a highway, a DOT maintenance route or a county assignment. Its legal status is not assumed. Three block comparisons use exact #403 routes. [BW-2E5C626F30582104](BW-2E5C626F30582104.json) reuses the original approach as in [#414](https://github.com/Horizon88/land-app/tree/6ec10bfbf5d94dbe41fccc9968850617178e2e90/docs/snowrecon_us/broadwater). Neither added parcel intersects that approach. No alternative route has been inferred.

The builder intersects each reversed line with cadastral polygons, TIGER 2025 county boundaries, PAD-US fee polygons, BLM Surface Management Agency classes, Montana trust tracts, Idaho surface management, MLRS and Idaho easement layers. It partitions at overlay boundaries in local UTM and apportions each original segment's metres by length. Repeated parcel entries count once toward the outside parcel count and every traversal contributes distance. On-site distances are tracked separately. No alignment is invented over an off-network gap.

Class requires a single cadastral ID and consistent land evidence. Conflicting overlays, missing parcels, unclassified land, and Montana exempt or unclassified cadastral records under a private surface label stay unknown. No gap is presumed to be a road right of way. Any unresolved outside portion makes the overall class unknown while preserving measured private crossings. Small boundary fragments remain in the JSON at full precision.

The sources file records winter and rights searches. Per-route receipts give the exact layers and fields. A no_record_found result is limited to the checked spatial records. A not_queryable result indicates unresolved instrument terms or no aligned geometry. Only authorized road, highway and easement case leads are shown. IDL line contacts index the containing interval for research and do not imply rights over that interval. Legal instruments, county petitions and vacation orders still require verification. Resort status is copied from the existing screen or marked pending.

## Winter limits

The [prior UDOT review](../../../data/snowrecon_monte_cristo_access.md) confirms the seasonal SR-39 Monte Cristo closure. The current seasonal page, reopening notice and traffic page returned HTTP 403. The former study map service returned 404. The gate relative to the junction near milepost 53 is **unknown**. No Utah segment was promoted. MVUM timed out on the small Broadwater query after retries. Boundary's published assignments are already represented. A county service trigger or a route priority alone cannot establish plowing. County searches are limited to the linked public pages and catalog results. A missing result does not establish the absence of a record.

## Reproduction

Use an empty scratch directory, the shared PAD-US MT and ID archives and TIGER county archive. Run the stages in order with the project Python environment. Public services can change. The dated agency checks in sources.json are separate from the geometry replay.

```
for step in fetch surface pad build publish
do
  python scripts/snowrecon_access_chain.py "$step" "$work" || exit 1
done
python -m pytest tests/test_access_chain.py tests/test_county_roads.py
CHAINS_ONLY=1 node tests/access_rights_browser.cjs
```

Disk readings were 8.8 GiB before acquisition, 7.2 GiB during the overlays and 7.1 GiB during checks. Shared tiles were preserved.
