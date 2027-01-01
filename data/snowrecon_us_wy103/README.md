# Wyoming ranking and Nevada forest edges · 1 January 2027

[Phone cards](../../docs/snowrecon_us/wy103/index.html) · [Stop record](stop.json) · [Disk and transfers](disk.json)

No new lead or 1 m measurement. Wyoming reached the specified stopping point. Nevada lacks verified ownership for every retained corner. No change to tiers, claims, scoring or shared gates.

## Wyoming

Continue [#667's ranking](../snowrecon_us_wy101/ranking.json) by reachable private area × high-cell height above provisional floor. Retain earlier diagnostics, boundary holds, exclusions and prior native citations in that ledger. Skip represented roots. Recheck shared edges and full recorded parties in memory. Two disjoint singletons share a party code. A point never connects them. Recheck the 1/3″ high cell, PAD-US, SMA, state and county per parcel, then cut admissible overlaps before fitting each connected footprint. Keep singles independently.

| Batch | Blocks | Eligible roots | Layouts | No connected descent | Best coarse return (m) | Clear both |
|---|---:|---:|---:|---:|---:|---:|
| [1](batch1.json) | 16 | 14 | 22 | 5 | 141.908935546875 | 0 |
| [2](batch2.json) | 16 | 16 | 23 | 6 | 74.3546142578125 | 0 |

SMA overlap widths on roots 13782810000600 and 44181140000200 were 51.15699926093454 and 356.05618889064596 m. Addition 14841920000300 measured 26.72423132895563 m. All exceed 5 m. The tables include depths, widths, contacts, own fits and travel. The 34 measurable descents missed the calibrated shortlist. Eleven had no connected 15–25° descent, so no numerical return exists. Two consecutive empty batches end this run. Unsearched ranks remain outside the stop point. No layout awaits lidar from these batches.

[Public operating-land retry](retry.json) compares current Wyoming party tuples to the Idaho exempt file for Lincoln and Colorado file for Carbon. One non-club exempt match, no club match. Neither a negative match nor an unrelated exemption clears indirect control. All three remain unresolved. Keep the [prior operating reviews](../../docs/snowrecon_us/wy101/summary.json) and all 18 exclusions. Parcel 41171510003300 remains a five-station floor near miss with R² 0.9895205550133657.

## Humboldt-Toiyabe

[Sources and residuals](coverage.json) · [Parcel hashes](strip.json) · [High cells and floor triage](corners.json) · [Ownership holds](blocks.json) · [Prior APNs](citations.json)

Use the nine published Nevada envelopes plus the 166 earlier buffered windows. In EPSG:5070 take 1 km along the dissolved USFS fee boundary, retaining each intersecting private parcel separately. Require positive private SMA, remove other SMA, non-private PAD-US fee and Census tribal land. Use statewide geometry first, then #657 alternatives where they add coverage. Each key contains range, source, county and APN. Alternate surveys can overlap. Counts are source observations, not distinct legal holdings.

- NDWR returned 18,099 records. The two Lander sources returned 1,962 and 258, Nye 1,757 and Humboldt 1,521. The partial Elko layer had 15 records overall and zero in these envelopes. Exclude 23 statewide and 50 Humboldt records without usable identifiers. Preserve the [114 earlier gap windows](../ut97/windows.md) individually, including one filled, 53 positive under 100 m² and 60 at least 100 m². New gaps are recorded separately per range. Do not add overlapping margins.
- Of 5,286 observations, 439 cite prior work, 3,923 lie beyond 20 m (more than the tolerance plus a native cell diagonal) and 11 cross the working envelope and remain unresolved. Of the other 913, 81 lack a native cell center and 359 peak over 5 m from forest. Use the whole private footprint for terrain. Do not cut a return at a snow mask or test its bottom.
- Of 473 high cells, 415 have fewer than five stations. Retain 11 Ruby, 16 East Humboldt and 31 Independence. All 58 are in Elko. Their own 60 km GHCN fits give 13 qualified floors, 14 near misses and 31 without R0. East Humboldt 7520902 moves from five stations at the high cell to six and 2442.5921944246443 m on its footprint. A fit alone never qualifies a site.
- Shared boundaries and point contacts are recorded separately by length. Elko assessor HTTP 403 stands. Geometry cannot establish a recorded party. All 58 remain ownership_unverified. No eligible block enters the top 16 or the native queue. OpenSkiMap operating distances and the Nevada IRS file (13,722 records) cannot establish affiliation without identity. Building, high value, private club, subdivision, winter and legal access, title, restrictions, easements and sale status remain unresolved. Travel is in km.
- [Ruby 6510019](../nv91/README.md) stays a steep terrain review at 157.402587890625 m return, 441.0057059659807 m vertical and 4.692428192490379 days. [East Humboldt](../ut97/README.md) 8120026 + 8340014 and 8120026 + 8120027 + 8340014 stay pending_lidar_final with 113,341 missing cells. R2-NV-8090013 remains no_R0_floor. No repeat native measurements.

## Verification

Use the GIS environment, shared caches, #625 Wyoming unions and PYTHONPATH=scripts:data/gate76d. In fresh scratch run python scripts/snowrecon_wy103.py wy then nv. Run python data/s2p90/calibrate90.py > /tmp/wy103/cal and the publish stage. Live service versions can change. The [benchmark](control.json) recovers the west cell within 0.9009776540697114 m. Check offline with python -m pytest -q tests/test_wy103.py tests/test_wy101.py tests/test_wy99.py tests/test_private90.py and node tests/wy103_browser.cjs. Metered terrain jobs remove sparse files as they finish. Preserve shared tiles.
