# Montana national forest corners · 1 January 2027

[Phone view](index.html) · [Park dossier](../discretion-mt/park-49052034401010000.md) · [Lincoln handoff](handoff.json)

**No new candidate.** The Lincoln County pair (56439508101010000 + 56439517101010000) has road reach and 550.3675624626785 m of height above its own 1,303.6368320685715 m floor. The longest 10 m screening drop was 435.9237060546875 m. The best start satisfying the upper terrain check had 268.1290283203125 m. The native return was only **120.3916015625 m**, a shortfall of **29.6083984375 m**. The Sweet Grass benchmark has 482.558837890625 m of return.

The USGS Lincoln D24 grid had 6,095,250 matching native cells, zero differences and zero missing cells. Slopes over 35° cover 14.344323463157785%, with a 222 m longest stretch. Both mapped routes avoid sustained steep sections. The exposure screen identifies 33 m² above the return. Steepness is a warning. The short return determines the result.

The recorded class is timber or resource company. The corrected footprint changes easement coverage from 100% to 99.9970194518278% on NCED and 99.99701988313285% on PAD-US. Montana changes from 99.9860719553512% to 99.98581296721875%. Terms remain unresolved. MLRS historic sales and acquisitions had no intersections. Four listing samples had no hits within 250 m. Availability, title restrictions, legal winter access and indirect control remain unresolved. [Distances](handoff.json) are in kilometres.

## Boundary replay

At 08d169a6, [85 layouts](before.json) appeared disconnected. Keeping small overlaps alone exposed a second error. The corner used an EPSG:5070 export while neighbours used EPSG:4326. The source transformations displaced a shared line. We fetched all vertices together in EPSG:4326 at nine decimal places and projected them consistently. For 18040903101010000 + 18040904101010000 the old 0.9983578886047287 m gap became a 1,520.2748136541863 m shared edge. Its maximum overlap width is 1.419358463942714 m. The 191.174072265625 m coarse drop has only four stations for the footprint fit, so no R0 floor qualifies.

[68 layouts restored](replay.json) have widths and depths within 5 m. Of these, 21 lacked qualifying upper terrain, 18 had near-miss fits, 16 fell below the calibrated return threshold and ten lacked R0 floors. Three advanced to native evaluation. All 17 other formerly disconnected layouts still exceed 5 m. Their recorded edges now connect, so their reason is boundary review. No geometry was expanded across a gap.

| Restored layout | Native return (m) | Shortfall (m) | Base to road (m) |
|---|---:|---:|---:|
| Lincoln 56439507101010000 + 56439508101010000 + 56439517101010000 | 126.7845458984375 | 23.2154541015625 | 362.58905520359224 |
| Madison 25012713101010000 + 25012724101010000 | 103.74755859375 | 46.25244140625 | 1627.8116584833501 |
| Madison 25012713101010000 + 25012724101010000 + 25012725101010000 | 103.74755859375 | 46.25244140625 | 1627.8116584833501 |

All three fail on return and clear both mapped routes. The corrected Lincoln pair retains the original 120.3916015625 m return. All four have [native identity checks, travel distances, exposure and flags](layouts.json) and [land checks](handoff.json). The Madison pair and trio have five and six mapped historic sale intersections respectively. Deed limits remain unresolved.

## Search accounting

- [Park sections](sections.json) and [107 additional minutes viewers](minutes.json) yielded two closed oil and gas cases, no patent accession and no new segment-specific winter service. The archive sample includes the first 60 previously unchecked links and every 24th thereafter. No GLO search retry or contact.
- [Strip hashes and counts](strips.json) cover 19 named national forests. The DNRC query overfetches around simplified edges, then tests exact distance to the PAD-US national forest boundary in EPSG:5070. Of 88,054 records, 84,447 intersect the 1 km strip. Preserve the whole parcel for the true maximum. Clip each separately against nonprivate PAD-US fee land, tribal land and BLM SMA. 83,319 have private area. No raw strips are published.
- [Elevation windows](terrain.json) use the existing forest-edge engine’s projection, polygon and clipping functions with a strip-specific raster reader. A 12 m prefilter includes the 5 m allowance and cell half-diagonal. The highest in-lot cell centre selects the cell. Measure its footprint to forest and also report centre distance. 11,092 maxima are beyond 5 m, including [1,196 within the next 5 m](outside5.json). Another 136 lots lack a cell centre. The [Sweet Grass trio](benchmark.json) surfaces together, with the west cell 0.9009776540697114 m from forest.
- [11,926 corners](peaks.json) yielded [7,531 fits with five or more stations](floor_triage.json). [Prior references](citations.json) include #639, #656 and #660 and the eight closed Carbon windows from #665. Do not rerun Carbon. Rank each connected recorded group by private union area times its best new height above provisional floor. [All 5,976 ranks](blocks.json) retain weak fits for triage. The first rank’s five-station extrapolation to −14,119.788775907922 m is physically implausible. No layout inherits it.
- [Top 20](top.json) · [960 directed neighbour observations](neighbours.json) · [123 per-lot boundary checks](boundary.json) · [176 layouts](layouts.json). Enumerate connected one-to-three-lot sets including the corner. No point contact or gap bridging. State land is checked in addition to the three strip masks. Keep the recorded lot intact on every source where width and depth are both ≤5 m. Subtract only over-limit intersections and hold the layout for boundary review. The original strip hashes describe search areas only.
- Of 176 sets, two had prior citations. All other 174 ran through S2-P and S3, including diagnostics. A qualifying layout requires its own fit with at least six stations and r² ≥0.4. [All 36 floor near misses](near.json) remain ineligible even when another issue is the primary reason. Four layouts reached native evaluation.
- [Operating comparisons](operating.json) cover 15 mapped operating polygons with 1,766 complete comparisons among 1,978 intersections, plus 68 Moonlight subdivision references and the known controls. A map miss cannot clear control. [Land flags](land.json) identify ten built lots and three high-value lots. [Control exclusions](summary.json) remain last. No tier, score or claim changes.

## Reproduction

Use the existing shared data caches and the repository virtual environment. Run the following scripts in order from scripts/ with the listed stage arguments, using the repository root as working directory. Review Park mentions before cleaning that stage.

    snowrecon_park102.py sections archive minutes
    snowrecon_park102.py clean
    snowrecon_edge102.py forest ids parcels sma
    snowrecon_strips102.py prepare verify build
    snowrecon_terrain102.py inspect terrain
    snowrecon_rank102.py groups rank margins
    snowrecon_field102.py rings screen layers layouts terrain measure handoff
    snowrecon_publish102.py publish logs clean

The acquisition logs cover [Park](park-requests.json), [DNRC](strip-requests.json), [SMA](sma-requests.json), [operating checks](operating-requests.json), [terrain](terrain.json) and [field work](field-requests.json). Additional [Lincoln](pair-requests.json) and [Madison](madison-requests.json) logs cover native pair replays from the enclosing three-lot USGS inventories after catalog timeouts. Each run checked free space before requests, with a 6 GiB minimum and a 1 GiB meter. The 33 tile runs include 15 shared cache hits. Scratch was removed, preserving shared tiles.

Offline checks use `.venv/bin/python -m pytest -q tests/test_edge102.py` and `NODE_PATH=.west/node_modules node tests/edge102_browser.cjs`.
