# Valley County native returns and Idaho / Washington near misses

[Phone cards](index.html) · [68 measurements](layouts.json) · [USGS windows and identity](grids.json) · [Diagnostic register](register.json) · [Calibration, disk and transfer logs](summary.json)

## Valley County · 1 January 2027

All 68 layouts were measured. None reached 150 m. The best return was 132.2279052734375 m, short by 17.7720947265625 m. The return was the only missed gate for 65 layouts. Three also missed capacity. None qualified for discretion.

| Native return (m) | Layouts |
|---:|---:|
| 132.2279052734375 | 30 |
| 117.040771484375 | 9 |
| 106.03369140625 | 25 |
| 100.069091796875 | 2 |
| 91.8848876953125 | 2 |

All 72,420,183 valid window comparisons matched their source pixels. Across the overlapping layouts there were 535,521,945 required cells and zero missing. The three meters recorded 454,881,259 bytes combined. Minimum sampled free space was 24,543,141,888 bytes.

The [#679 comparison](../rescreen106/diff.json) has one reason for all 68 pending layouts. It stopped after measuring 15 newly eligible layouts. No existing exclusion was reopened.

| Prior reason | Layouts |
|---|---:|
| 15-layout limit | 68 |
| No indexed product | 0 |
| Non-COG | 0 |
| Partial coverage | 0 |
| Byte limit | 0 |
| DOGAMI control | 0 |
| WA DNR 403 | 0 |

We ranked by descending complete coarse return, then fewer lots and stable key, starting with the family previously measured at 132.2279052734375 m. The 32 distinct Valley lots form three groups for downloading. A shared grid saves repeat transfers. Each layout retains its own full permitted footprint, station selection, R0 floor, route search, capacity and road distance. A 10 m estimate cannot qualify a site.

The dated National Map queries returned three, two and four indexed tiles. All required cells were covered by USGS native 1 m data. The identity comparison counts valid pixels per window including overlapping margins. No alternate project fill, LAZ, DOGAMI or Washington DNR request was needed. The alternate-source gates still require two independent controls and, for LAZ, at least 99% coverage and every control cell within 0.5 m.

We rebuilt each lot from the county export and compared all source measurements with the [prior per-lot ledger](../rescreen106/sources.json). The pinned #668 function measures depth and inscribed diameter independently on each original lot. Neither measurement exceeded 5 m here. No sliver cut, hold or disconnection was applied. The width test uses measured width, not the length of a strip along a boundary.

[Neighbor, grouping and resort checks](../king101/Front/contacts.json) cover all 32 lots. Every layout has positive shared edges within a single recorded group. The [operating map replay](areas.json) found no ski-area boundary within 5 m or run or lift within 30 m on the layouts. Prior operating-name and club checks found no match. Indirect affiliations, full mailing comparisons and built-out subdivision status remain unresolved. The cards retain recorded class, improvement and high-value flags, route warnings, exposure and seven travel distances. Title, swap and deed limits, easements, winter access and sale status remain unresolved. No lead or decision request.

## One diagnostic register

Distances use each layout centroid and the cached SNOTEL inventory joined to usable GHCN USS records. The audit continues beyond 60 km only to locate station six. R0 uses only the original 60 km selection. No station was added and no floor changed.

* [Washington](../rescreen106/blocks.json) has 22 Columbia and eight Garfield corners. Rebuilt strip hashes match. Each has five stations, r² 0.6122076903424987 and no qualifying floor. The sixth is 470:OR:SNTL for 22 and 647:OR:SNTL for eight. Distances range from 71.66963731167934 to 86.2660454243314 km.
* [Idaho replay](../id79/review.json) contributes 492 Benewah and eight Shoshone historical discretion cases plus ten measured Shoshone holds. Nine other boundary holds have no measured return and remain in the source ledger. All 425 [original lot sets](../../../data/snowrecon_us_id79/records.json) are represented with prior return figures.
* [Benewah extensions](../gaps88/layouts.json) add eight unique layouts. Another 23 match exact sets above. All 500 distinct Benewah returns are 149.014404296875 m, short by 0.985595703125 m. The 18 measured Shoshone returns are 149.95263671875 m, short by 0.04736328125 m.
* [Idaho County](../discretion-id/RP38N14E270010A.md) remains under operating land review at 147.969970703125 m, short by 2.030029296875 m. Mapped runs cross other timber holdings without a ski-area boundary match.

All 549 rows are diagnostic only. Historical labels do not create candidates. No road or capacity discretion applies.

## Replay

Use the project Python environment and pinned shared caches. Set SNOW_NEIGHBOUR_WORK to fresh scratch and stage the existing S2 calibration inputs including grid.npz under cal. The S2 and S2-P calibration with M1 reproduced Sweet Grass at 2236.420707153126 m floor, 482.558837890625 m return and 804.4054647218741 m vertical with steep review. Yellowstone Club remains excluded last.

```sh
root="$SNOW_NEIGHBOUR_WORK"
mkdir -p "${root}wa" "${root}ben"
for dir in "$root" "${root}wa" "${root}ben"; do echo 0 > "$dir/bytes"; done
PYTHONPATH=scripts:data/gate76d:data/s2p90 python -c 'import os, calibrate90 as c; c.cal.W=c.Path(os.environ["SNOW_NEIGHBOUR_WORK"])/"cal"; c.cal.DOC=c.cal.W; c.run()' > "$root/cal.log"
python scripts/snowrecon_c68.py acquire prepare verify native
SNOW_NEIGHBOUR_WORK="${root}wa" python scripts/snowrecon_c68.py washington
SNOW_NEIGHBOUR_WORK="${root}ben" python scripts/snowrecon_c68.py benewah
python scripts/snowrecon_c68.py register finish
env -u PYTHONPATH -u SNOW_NEIGHBOUR_WORK python -m pytest -q tests/test_c68.py tests/test_rescreen106.py tests/test_se103.py tests/test_edge102.py::test_permitted_slivers tests/test_corners97.py::test_sweet_grass_corner tests/test_corners97.py::test_frozen_inputs tests/test_king101.py tests/test_eor100.py tests/test_id98.py tests/test_id95.py tests/test_ranges79.py tests/test_coverage88.py tests/test_private90.py tests/test_union90.py tests/test_warners96.py tests/test_search_gate2.py tests/test_regate74.py tests/test_blocks_ut_nv_id.py::test_replay_claims_and_budget tests/test_us72.py data/s2p90/test_private.py data/gate76d/test_module.py tests/test_wa_lpc_pdal.py::test_ground_and_controls tests/test_or3_wa_native.py::test_two_control_gate tests/test_lidar69.py::test_closure_and_gates --tb=short && node tests/c68_browser.cjs && node tests/se103_browser.cjs && node tests/rescreen106_browser.cjs && python scripts/check_snowrecon_story.py
```
