# Baker approach and southeast Idaho returns · 2 January 2027

## Baker

The outcome remains `report_ready_with_stated_unknowns`. [Approach evidence](baker.json) covers the four lots and both approaches. The ORMAP web map returned ArcGIS error 403 at the recorded UTC time. There was no retry. Each map search reference is a BLM PLSS first division from the intersected layer (3), not a verified ORMAP sheet number. All map-face dedications, easements, exceptions and reservations remain unknown. The earlier GLO 401 stands.

Chainage starts at the measured stop. Segment 0 is a separate 51.591244 m ODOT gap. Segment 1 starts the TIGER chain with a 75.924815 m gap recomputed from the archived line coordinates (original 75.924843 m). Segments 2–11 continue to 15,092.666671 m. The differences in gap length do not measure drivable connections.

The [request ledger](http.json) identifies TransGIS layers 164 (inventory), 349 (jurisdiction) and 310 (maintenance). Intersect the archived approach in EPSG:26911 with each agency's 20 m line buffers independently. Totals can overlap. Only unique full-length coverage gets a quoted agency. Four segments have US Forest Service coverage, three County and three mixed or incomplete. Neither gap gets an agency. Unit 5301 touches the final segment. No MVUM permission, public dedication, winter service or deed right is established. The Baker County map labels are on page 1.

## Partial Idaho coverage

[Bottom ledger](bottoms.json) uses the distinct count from #651, excluding the 40 selected. The raw window counts overlap by 12. The 1,073 below-cut stops have no saved coordinates, so no per-window assignments or individual results are inferred. The remaining 259 are ranked on calibrated 10 m return without a snow mask. All 15 with at least 50 m of estimated upper rise, the first 12 overall and each county's first were checked (27 distinct). Others retain the exact upper margin. Ranks 187 and 192 matched the endpoint drop but the complete trace could not be recovered. Only endpoint lots were checked there.

[Prior sets](excluded.json) and [coverage](covered.json) reconcile the #651 singleton and 18 Bear Lake sets from #691 (one replay) and #700 (17). No cached bottom fell in these full outlines. Bannock A021-202 (#779) is excluded by its pair of service identifiers. Cache UT is outside scope. [Trace diagnostics](traces.json) describe the original corridor only. The [block ledger](blocks.json) supersedes those estimates for each independently searched layout. See [adjacency](neighbors.json), [record verification](verification.json) and [public cuts](cuts.json). Matching was in memory. Missing records cannot establish a group.

Of 99 layouts, 42 had five stations, three had no qualifying floor, 22 were empty or multipart, two had unverified identity, and Franklin-10075 had a 10 m coverage gap (original high estimate 33.620543 m below floor). Fifteen fell short on estimated vertical. Twelve additions lacked track contribution and demonstrated need for road or capacity. Unproven roles remain unknown and do not lower the floor. Upper estimates by lot are cell heights, route roles are intersected metres. The permitted footprint keeps overlaps of at most 5 m in both dimensions per source. The native cases are single lots.

| Site | Native return m | Start m | Own floor m | Road m | Days |
|---|---:|---:|---:|---:|---:|
| Bear Lake-5702 | 185.268799 | 2245.693115 | 2130.053030 | 75.393624 | 3.043190 |
| Caribou-3659 | 124.418945 | 2190.239990 | 2143.967621 | 1430.987375 | 1.245836 |

[Full precision, all stops summary, travel and exposure](native.json). Caribou's best stop within 1 km starts below its floor. Bear Lake clears terrain only. Of 13 contacts within 5 m, the same-record neighbor shares 1,204.169674 m of edge but is unnecessary. The independent USFS permit sample has only five distant shapes. The [whole-lot operating comparison](review.json) includes OpenSkiMap and 457 Bear Lake county keyword records. It cannot resolve parent entities, mailing matches or unrecorded clubs. The [diligence record](../../docs/snowrecon_us/ends128/review.json) lists outstanding unknowns. A private plowing application on the county site gives no parcel-specific permission. The [GNIS shortlist](prepared_peaks.json) uses the native high cell. Proximity alone cannot establish a summit association. No peak registry change.

## Verification

Use the repository Python environment with scripts on PYTHONPATH. Run `python -m pytest -q data/snowrecon_us_128` and `node data/snowrecon_us_128/browser.cjs` from the repository root. The latter follows the Bear Lake link at 390 and 1280 CSS pixels. The pinned calibration replay in control.json matches data/s2p90/control.json. The cached MT96 and Sweet Grass stop controls are in idwa110. Native tile logs and 10 m terrain logs record deletion after use. Range requests are separate from the parcel meter.

The acquisition helpers describe this dated run. Do not replay denied endpoints. The offline publication step is `python -m data.snowrecon_us_128.publish` followed by `node scripts/dossier_targets.mjs` with the county boundary cache available. It reuses the archived retained outlines. Raw tiles, intermediate grids and identity fields are not part of the package.
