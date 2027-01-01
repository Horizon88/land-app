# Nevada corridor review · 2027-01-01

[Phone cards](../../docs/snowrecon_us/nv83/index.html) · [Trace ledger and disk log](review.json) · [Cache ruling](../../docs/snowrecon_us/discretion-ut/cache-16-014-0002.md)

## Scope and disposition

From #584's 11,774 terminal leaders, exclude the 572 paths with a completed parcel query, local ledger hits and earlier #571/#576 window probes. Apply the same probe key as #584 (tile, rank and vertex count). Within each requested range take 40 in descending 10 m return × r_median, breaking ties in archive order. References identify the gate archive and one-based JSONL line. The original drop, rank and full trace are read from that archive. No floor mask or return-bottom elevation filter is applied.

| Range | Corridors | Qualifying off public | Parcel lookups | Blocks | Native measurements |
|---|---:|---:|---:|---:|---:|
| Ruby | 40 | 0 | 0 | 0 | 0 |
| Jarbidge | 40 | 0 | 0 | 0 | 0 |
| Independence | 40 | 0 | 0 | 0 | 0 |
| Toiyabe | 40 | 0 | 0 | 0 | 0 |
| Santa Rosa | 40 | 0 | 0 | 0 | 0 |

Replayed every complete trace against cached Nevada PAD-US 4.0 fee polygons in EPSG 32611. The #584 lookup rule requires either an off-public endpoint or at least half the length off public land. Every endpoint lies on public land. Adding public SMA polygons could only reduce the remaining length. Of 200 traces, 196 are entirely covered. The four exceptions are retained below.

| Range | Reference | Outside (m) | Total (m) |
|---|---|---:|---:|
| Jarbidge | 76d/0:50 | 197.2875990089948 | 1610.5382386916262 |
| Jarbidge | 76d/0:52 | 210.25546291358305 | 1634.3860018001274 |
| Independence | 74d/NV:203 | 196.8264134189161 | 1213.380951166244 |
| Santa Rosa | 74d/NV:131 | 0.0008034450002014637 | 1293.2590180780462 |

No new parcel reached the adjoining-lot, same-owner, forest-corner, own-floor or lidar stages. No new near misses or candidates. No county, operating-area or IRS lookup was needed for a new footprint. No Rule 10 clearance is inferred. This sample makes no regional closure claim.

## East Humboldt · acquisition closed for this round

Both 8120026+8340014 and 8120026+8120027+8340014 remain pending_lidar_final. The [2026-12-31 TNM and public index result](../ut81/east.json) showed three unchanged 1 m projects. No requery. The [original LAZ controls](../nv78/report.json) support only 527 and 663 of 113,341 missing centres by project, below 99%. No fill. Both footprints retain their own station fit, seven travel distances and per-lot public widths from [the native ledger](../gate76d/nevada.json). Ownership is unverified. Rules 7 and 10 remain open.

## Verification

Use the #584 environment and cached Nevada PAD-US archive. Append data/nv83 to PYTHONPATH. Run python data/nv83/review83.py from the repository root. The replay stops if any selected trace requires parcel work. It uses no network or scratch tiles. Run python data/gate76d/calibrate.py for cached controls, then pytest on data/nv83, data/ut81, data/nv78, data/gate76d, tests/test_search_gate2.py, tests/test_regate74.py and tests/test_id74.py. Run node tests/nv83_browser.cjs and node tests/ut81_browser.cjs for card controls and exclusion order.
