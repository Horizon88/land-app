# Idaho and Washington · Return stops

[Phone cards](index.html) · [Source ledger](inventory.json) · [Measurements](stops.json) · [Native grids, meters and Clearwater exclusions](sources.json) · [Controls](controls.json)

**Partial coverage, 1 January 2027.** Fifteen of 57 eligible layouts were rerun. None reached 150 m even without a road constraint. No new lead, discretion case or report-ready package. The other 42 layouts remain queued with their exact earlier measurements.

| County | Rerun / eligible | Best return (m) | Short by (m) | Mapped road from that stop (m) |
|---|---:|---:|---:|---:|
| Idaho | 2 / 2 | 143.8876953125 | 6.1123046875 | 745.6646342638336 |
| King | 1 / 1 | 139.5887451171875 | 10.4112548828125 | 391.8792866032567 |
| Valley | 10 / 35 | 132.2279052734375 | 17.7720947265625 | 11.838159381551852 |
| Bear Lake | 1 / 18 | 96.2393798828125 | 53.7606201171875 | 30.426200542746063 |
| Bonner | 1 / 1 | 67.06005859375 | 82.93994140625 | 267.5347906958778 |

The search counted 2,724,615 endpoints. An endpoint is distinct within a layout. Overlapping layouts can share stops. All 15 maximum returns ended within 1,000 m of a mapped road. Proximity confers no legal or winter access.

## Scope and selection

The ledger retains 322 native source records, including repeated measurements of the same land. Each key starts with its source PR. Screening used a 120–150 m return, a return of at least 150 m with only road failing at up to 2,500 m, or supported vertical or relief within 20 m of 150 m on either side. No road-only miss qualified. The queue contains 57 unique lot sets. One layout per county came first, then the remaining high-return Idaho County singleton, then fewer failed gates, fewer parcels, higher return and stable source key. The limit leaves 25 Valley and 17 Bear Lake layouts queued.

* [#594](../bitterroot80/report.json) and [#604](../id83/report.json) retain the RP38N14E270010A final separately. The 143.8876953125 m result belongs to RP36N14E110010A.
* [#613](../floor86/compare.json) covers Washington own-floor replays. Four 131.211669921875 m King records stay out. [#666](../king101/king.json) classified two as contact only. Two are ownership unverified in [#679](../rescreen106/diff.json). The [#636](../private91/sites.json) King singleton is a different parcel. Its recorded class remains unknown and its assessed value is flagged high.
* [#622](../gaps88/layouts.json), [#630](../retry90/layouts.json), #636 and [#644](../recovery93/kootenai.json) retain Kootenai and Benewah finals. The [Shoshone and Benewah register](../c68/register.json) preserves their exact 0.04736328125 m and 0.985595703125 m shortfalls. The [two older Idaho floor misses](../floor86/gaps.json) stay outside the qualified population. [Pierce](../recovery93/pierce.json) has incomplete native coverage.
* [#651](../id95/sites.json), [#655](../id98/README.md), [#666](../king101/native.json), [#672](../se103/layouts.json), [#679](../rescreen106/native.json), its [Bear Lake replay](../rescreen106/bear.json) and [#690](../c68/layouts.json) supply the remaining checks. Lemhi, Custer and Gem ownership gaps remain unresolved. #655 added no complete native measurements.
* North Idaho includes all four native cases from [#669](../../../data/id102/review.json). Blaine returned 106.212646484375 m, outside the bands. Three Clearwater measurements at 77.939697265625 m belong to the 48 resort exclusions in [#675](../../../data/id105/diff.json). Those 48 are listed separately in sources.json. No other #675 Idaho corner reached native screening. No exclusion was reopened.

## Method

The [pinned #689 sweep](https://github.com/Horizon88/land-app/blob/10f52814ff60190a99c28af57d9b6ba36bfd4e67/scripts/snowrecon_sweep109.py) retains the highest reachable start at each stopping cell along strictly descending 15–25° arcs. The adapter supplies the local UTM zone, native window and mapped road layer. Bilinear 3 m analysis uses only verified USGS 1 m inputs. Across seven grids including the MT96 control, 63,207,549 source pixel comparisons had zero differences. The 15 layouts had 75,157,883 required cells, zero missing. The Valley catalog refresh returned HTTP 504, so the replay used #690's pinned product list and matched the grid hash. No WA DNR request or alternative lidar fill.

Each full lot was measured separately against each public source using #668. Only widths or depths above 5 m permit subtraction, with the remainder retained. Rebuilt WGS84 outlines and native window sampling can differ from earlier exports. The Bonner return changed from 67.0599365234375 to 67.06005859375 m. Bear Lake supported vertical changed from 137.8677769483179 to 138.4261265576929 m. Both ledgers preserve the original and current values. The only multi-lot replays are connected Valley sets verified against the [neighbor and same-record ledger](../king101/Front/contacts.json). Original neighbor evidence remains linked through the source PRs.

Each rerun uses its own R0, the unchanged S4–S6 decision and a fresh operating-map check. The cards carry seven travel distances, assessed and improvement flags, steep share and longest section, cat and descent checks and exposure above the return. Parent affiliations, subdivision, title, deed and swap limits, easements, winter rights, sale and avalanche safety remain unresolved. M1b stays off. No changes to tiers, scores or claims.

MT96 reproduced 157.9189453125 m at 784.0867941459047 m and 23 in-range stops. Sweet Grass reproduced 482.558837890625 m on its calibrated grid. S2 and S2-P kept the trio together at 2236.420707153126 m floor and 804.4054647218741 m vertical with steep review. Yellowstone Club remained excluded last.

## Replay

Use the project environment with scripts on PYTHONPATH and #689's commit locally available. Stage the shared Sweet Grass calibration cache including grid.npz in cal under a fresh SNOW_NEIGHBOUR_WORK root. Total metered transfer was 403,097,255 bytes. Minimum sampled free space was 17,414,500,352 bytes. Delete only the run's scratch copies after verification.

```sh
root="$SNOW_NEIGHBOUR_WORK"
for suffix in "" mt lots extra bon; do
  mkdir -p "$root$suffix"
  echo 0 > "$root$suffix/bytes"
  SNOW_NEIGHBOUR_WORK="$root$suffix" python scripts/snowrecon_idwa110.py acquire
done
PYTHONPATH=scripts:data/gate76d:data/s2p90 python -c 'import os, calibrate90 as c; c.cal.W=c.Path(os.environ["SNOW_NEIGHBOUR_WORK"])/"cal"; c.cal.DOC=c.cal.W; c.run()' > "$root/cal.log"
python scripts/snowrecon_idwa110.py controls inventory measure finish
env -u PYTHONPATH -u SNOW_NEIGHBOUR_WORK python -m pytest -q tests/test_idwa110.py tests/test_c68.py tests/test_rescreen106.py tests/test_se103.py tests/test_edge102.py::test_permitted_slivers tests/test_corners97.py::test_sweet_grass_corner tests/test_corners97.py::test_frozen_inputs tests/test_king101.py tests/test_eor100.py tests/test_id98.py tests/test_id95.py tests/test_ranges79.py tests/test_coverage88.py tests/test_private90.py tests/test_union90.py tests/test_warners96.py tests/test_search_gate2.py tests/test_regate74.py tests/test_blocks_ut_nv_id.py::test_replay_claims_and_budget tests/test_us72.py data/s2p90/test_private.py data/gate76d/test_module.py tests/test_wa_lpc_pdal.py::test_ground_and_controls tests/test_or3_wa_native.py::test_two_control_gate tests/test_lidar69.py::test_closure_and_gates --tb=short && node tests/idwa110_browser.cjs && node tests/c68_browser.cjs && node tests/se103_browser.cjs && node tests/rescreen106_browser.cjs && python scripts/check_snowrecon_story.py
```
