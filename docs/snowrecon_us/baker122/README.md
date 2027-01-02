# Baker County capacity follow-up

**No verified lead.** The strongest measured extension reached 2.941632539819497 days, short by 0.058367460180503 day. The capacity threshold is three days with no discretion. The original pair has no additional same-block neighbour with a positive edge.

## Prechecks

The [prior and original-site checks](precheck.json) begin with #779. Its three qualifying snow fits had no upper terrain above the floor. No terrain-clear layout remained.

| Original site | Start (m) | Floor (m) | Road (m) | Return (m) | Days |
|---|---:|---:|---:|---:|---:|
| B02035 + B02067 + B04405 | 2383.265137 | 1745.834290 | 75.924843 | 186.711914 | 1.940426487 |
| B02006 + B02010 | 2227.976318 | 1769.744689 | 292.501405 | 166.687988 | 0.723039788 |

## Land and measurement

Baker's [county taxlots](https://services3.arcgis.com/QNL6ESLaMOiSE2DQ/arcgis/rest/services/Baker_County_Oregon_Taxlot_Shapefile/FeatureServer/0) supplied 16,722 polygons. Anonymous labels and connected components reproduced #767. The [assessment view](https://services3.arcgis.com/QNL6ESLaMOiSE2DQ/arcgis/rest/services/OWNERSHIP_BAKER_COUNTY_OREGON_Source_view/FeatureServer/0) supplied record comparisons. Entity and mailing data were checked in memory. See [flags](comparison.json), [all contacts and public cuts](contacts.json) and [positive-edge neighbours](neighbors.json). Both depth and width must be at most 5 m to leave an overlap untouched. Larger cuts preserve the remaining land. B02061 lost its direct edge to B02035 but kept its connection through B02067.

The [desk ledger](desk.json) enumerates 41 connected additions of one or two lots to the triple. All have eight stations and the same floor. The screen counted skiable cells above that floor before the reach check. In 23 cases at least one added lot had none. Ten more ranked below the eight selected by potential added acreage. No measured capacity is assigned to those 33. The original pair used the existing #767 measurements.

Three USGS 1 m products supplied aligned cells in the original order. Each source was removed before opening the next. The original triple reproduced its #767 native cell hash. The #689 stop search uses a 3 m routing grid from these cells. Each replay found 868 eligible endpoints, all on one connected component at a maximum travel grade of 25°. The original 186.7119140625 m return persisted. All eight mapped cat routes and descents avoid sustained slopes above 35°. The 1,820 m² overhead screen indicates possible exposure. Avalanche safety remains unresolved.

[Attribution](attribution.json) partitions the measured component's above-floor ski cells by lot. The removal diagnostic subtracts those cells at fixed vertical and assumes all other cells stay reachable. It is a role check, not another measured layout. Every addition contributes needed capacity. [Route-only fits](route-fits.json) reproduce the site floors. B04405 carries neither route nor reachable skiing in these eight loops. Its removal leaves the same floor. Two [unmeasured substitutions](alternatives.json) retain the five-lot ceiling. B02061 contributed 50.199 acres and B02050 contributed 36.353 acres in separate measured loops. Those figures cannot be added to the best result without rechecking the substituted route and reach. The eight-replay limit has been used.

No site advanced to full due diligence. County flags alone cannot settle resort or club control, parent companies, subdivision status, title, easements, winter access or availability. All remain unresolved. [Travel](travel.json) gives seven straight-line distances in km. No new reported or picked plot triggered the peak-photo rule.

## Guard controls

The [guard fixture](guard.json) uses the pinned #765 diagnostic and Sweet Grass polygons and tracks. Lot 20 in both 180496 triples is centroid_only. Without it, the route pairs have five stations and no floor. Their held-floor diagnostics still give 150.232666015625 m and 3.417159437465631 or 3.1433090007524584 days.

Sweet Grass first, north and west remain together in the benchmark. West counts in the full layout's 7.797399069314837 days. The pair already reaches 4.742419609834572 days and the same road. None of the four archived tracks enters west. Under the clarified rule west is centroid_only for the snow fit. Both fits independently give 2236.420707153126 m. The 482.558837890625 m return, 804.4054647218741 m vertical, steep review and unresolved resort status remain unchanged.

## Verification

Use the repository Python environment with PYTHONPATH=scripts. Run pytest on tests/test_baker122.py and run tests/baker122_browser.cjs with Chrome and Playwright. The [meter](disk.json) records 229,993,180 bytes and the lifecycle of each source tile.

For a fresh run use a clean output copy with shared caches. In snowrecon_baker122 run acquire, prepare and controls. In snowrecon_baker_native122 run stage, desk, replay, account and check_original. Run snowrecon_publish_baker122.py, rebuild dossier_targets.mjs and run cleanup in snowrecon_baker122. The acquisition is manual. No workflows changed.
