# Reported US sites · lidar provenance

[Phone cards](index.html) · [21 layout records](ledger.json) · [Seven before-and-after records](changes.json) · [Run meter](audit.json)

1 January 2027. This audit changes no original package, score, tier or frozen result. It records one lost discretion case, a separate unverified Nevada diagnostic and no promotions.

## Two returns that start below the snow floor

**Park · start_below_floor.** The pair’s 147.8497314453125 m return is only 2.1502685546875 m short, but starts at 1968.291748046875 m. That is **257.42980343981844 m below** the 2225.7215514866934 m floor. The common evaluator removes discretion in this audit. Among starts at or above that floor, the best return drops 118.640625 m and ends 1845.5245087036085 m from a mapped road.

**Ruby · ownership_unverified.** The 213.51025390625 m return ends 798.0275322216349 m from a road. It starts at 2277.5947265625 m, **164.99746786214428 m below** the 2442.5921944246443 m floor. The older 157.402587890625 m figure reproduces from a start at 2444.29736328125 m, but that line ends 1672.150220811097 m from a road. The below-floor label applies to the closer line. Neither line supports discretion. Ownership remains unverified.

Neither layout has an above-floor start among the enumerated downhill stops within 1,000 m. The alternative search checks the highest reachable start at each endpoint on the same graph. A mapped road confers no legal right or assurance of winter access.

## Native measurements

| Layout | Return m | Endpoint to road m | Start minus floor m | Outcome |
|---|---:|---:|---:|---|
| Shoshone | 149.95263671875 | 570.2933874880906 | 457.3874874178923 | discretion_final |
| Benewah | 149.014404296875 | 825.9255702620864 | 223.25514862446676 | discretion_final |
| Idaho County dossier | 147.969970703125 | 700.6680473727479 | 240.29375888254526 | discretion_final · operating land review |
| Park | 147.8497314453125 | 551.2227408863032 | −257.42980343981844 | Floor failure |
| Ruby | 213.51025390625 | 798.0275322216349 | −164.99746786214428 | Floor failure on this line |
| Carbon single | 172.336669921875 | 213.84014163389713 | 139.81109144875154 | Easement terms unknown |
| Carbon pair | 172.336669921875 | 213.84014163389713 | 139.81109144875154 | Easement terms unknown |

All seven earlier headline measurements predate #689. The table orders them by absolute return gap. The four smallest gaps retain their exact return figures. Only the first three retain discretion, short by 0.04736328125, 0.985595703125 and 2.030029296875 m respectively. Idaho I01 is a different site. King was already below target and its start is also 103.2809910437602 m below its floor.

The change table subtracts the earlier headline from the new figure. Shoshone, Benewah and Park had endpoint figures. The other four earlier road gaps measure parcel proximity. Ruby also selects a different line. These differences measure changes in method or footprint and do not show movement of roads. All seven station sets and floors reproduced exactly. Cat and descent clearance stayed unchanged. Exposure is a route-specific D8 source area, not an avalanche safety finding.

## Sources and method

For each replay, the ledger gives the SHA-256 of the 1 m window supplied to #689 and a separate full mosaic hash, valid-cell count and mismatch count. Each full mosaic was compared against original USGS source pixels on the native lattice, in first-valid order. Six mosaics cover seven layouts because Carbon shares a window. All had zero differences. No 10 m evidence governed a result.

* Shoshone and Benewah use [ID79 source windows](../../../data/snowrecon_us_id79/audit.json), [terrain](../id79/review.json) and [final evidence](../discretion-id/evidence.json). Idaho County uses [IDW13](../bitterroot80/run.json) and [the earlier dossier](../id83/report.json).
* Park uses the [site93 frame](../site93/park.json) and [earlier sweep](../sweep100/park.json). Ruby uses [NV91](../../../data/nv91/review.json). Carbon uses [original tile transforms](../../../data/snowrecon_us_interior80/native.json), [county fee and easement evidence](../../../data/snowrecon_us_carbon83/carbon.json) and [the two reported layouts](../discretion-wy/cards.json).
* Parcel sets and adjoining-lot checks were inherited. Each replay uses full individual county outlines, including the Nevada state parcel service for Elko. Existing per-source depth and width checks place the public slivers within 5 m. They remain intact. Easements remain intact too. Carbon uses the county outlines together, with no seam cut from a second export. Its earlier state-map and stricter survey diagnostics remain separate. No new ownership inference was made.
* The [pinned sweep](https://github.com/Horizon88/land-app/commit/10f52814ff60190a99c28af57d9b6ba36bfd4e67) uses bilinear 3 m analysis from 1 m inputs. It enumerates continuous 15–25° stops, preferring the largest drop meeting both return and road limits, otherwise showing the longest diagnostic. Capacity uses reachable terrain. Steepness remains a warning where mapped paths avoid sustained steep cells. The [common decision function](../../../scripts/snowrecon_ravalli_eval113.py) checks the actual start against the own-footprint fit. Sensitivity fits never govern. A below-floor start, road or capacity miss, unverified ownership or two misses cannot receive discretion.
* The existing [MT96 pair](../report-ready/mt96/loop.json), [King](../idwa110/stops.json), [Idaho I01 and eight Kootenai choices](../idwa111/blocks.json) already have #689 stops and native window hashes. MT96 exposure counts the [325 one-square-metre cells](../reach109/short-cells.json). The frozen [Cache and Summit stops](../../../data/ut110/stops.json) are read-only, with earlier route and exposure evidence from [UT94](../../../data/ut94/review.json) and [UT100](../../../data/ut100/review.json).
* [Sweet Grass](../gate74/calibration.json) stays a control. Its digest is the cached **3 m analysis** hash from [the control sweep](../idwa110/controls.json), not a native digest. The start is sampled at the published route endpoint. Its original mapped gap is retained. [Exposure](../site87/sites.json) and [travel](../sweetgrass-rule10/review.json) retain their original scope. The trio and the Yellowstone Club exclusion were checked in both modes.
* No Broadwater, Ravalli, MT-O19 or Utah replay. No Oregon retry. [Montana rank 4](../residual114/review.json) stays unresolved with a 307.5134723240649 m Nordic crossing. Title, winter service, indirect resort control and availability remain unknown unless separately documented.

## Replay

Use a fresh scratch path in SNOW_NEIGHBOUR_WORK with a copy of the shared Sweet Grass calibration cache in cal, and the project environment with scripts on PYTHONPATH. Preserve the original shared files. The archive reader needs #702 and #689 locally. The acquisition stage requests geometry fields only. Remove the run-specific copies after verification.

```sh
root="$SNOW_NEIGHBOUR_WORK"
PYTHONPATH=scripts:data/gate76d:data/s2p90 python -c 'import os, calibrate90 as c; c.cal.W=c.Path(os.environ["SNOW_NEIGHBOUR_WORK"])/"cal"; c.cal.DOC=c.cal.W; c.run()' > "$root/cal.log"
python scripts/snowrecon_provenance115.py outlines acquire more verify controls measure failures publish
env -u PYTHONPATH -u SNOW_NEIGHBOUR_WORK python -m pytest -q tests/test_provenance115.py tests/test_o19_114.py tests/test_mt163.py tests/test_residual114.py tests/test_queue113.py tests/test_ravalli112.py tests/test_mtfinish.py tests/test_queue112.py tests/test_mtqueue111.py tests/test_report110.py tests/test_reach109.py tests/test_idwa111.py tests/test_idwa110.py tests/test_c68.py tests/test_rescreen106.py tests/test_se103.py tests/test_edge102.py::test_permitted_slivers tests/test_corners97.py::test_sweet_grass_corner tests/test_corners97.py::test_frozen_inputs tests/test_king101.py tests/test_eor100.py tests/test_id98.py tests/test_id95.py tests/test_ranges79.py tests/test_coverage88.py tests/test_private90.py tests/test_union90.py tests/test_warners96.py tests/test_search_gate2.py tests/test_regate74.py tests/test_blocks_ut_nv_id.py::test_replay_claims_and_budget tests/test_us72.py data/s2p90/test_private.py data/gate76d/test_module.py tests/test_wa_lpc_pdal.py::test_ground_and_controls tests/test_or3_wa_native.py::test_two_control_gate tests/test_lidar69.py::test_closure_and_gates --tb=short && node tests/provenance115_browser.cjs && node tests/residual114_browser.cjs && node tests/queue113_browser.cjs && node tests/queue112_browser.cjs && node tests/idwa111_browser.cjs && node tests/idwa110_browser.cjs && node tests/c68_browser.cjs && node tests/se103_browser.cjs && node tests/rescreen106_browser.cjs && python scripts/check_snowrecon_story.py
```
