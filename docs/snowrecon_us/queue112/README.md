# Valley County and the Montana return queue

[Phone view](index.html) · [Valley](valley.json) · [Montana](montana.json) · [Native results](stops.json) · [Connected additions](blocks.json) · [Evidence](audit.json)

1 January 2027 · Partial Montana coverage. The Idaho County and Kootenai comparisons remain [as measured in #700](../idwa111/README.md). Washington was already complete in the assigned inventory.

## Order and budget

* Valley q31–q42 are the last 12 rows of #700. They retain the same local labels, verified records and positive-edge tests. The TNM catalog returned HTTP 504. One retry returned HTTP 200 with the same three product URLs. The north-central Idaho window reproduced the archived grid.
* Montana starts with the 65 queued rows read by git show at a2c0d20c4987c0184ab27a429ad84014285fb064. The seven tied rows at priorities 22–28 belong to a separate search. Rank 86 is outside that tie and stays in this ledger at priority 83. No ranks beyond 90 enter this split.
* The next 16 rows in file order all use the same Ravalli grid. The two remaining checks out of 30 cover additions from the single-miss search. The other 42 Montana rows retain prior figures. The next priority is 49, rank 5. Queued means no new verdict.
* A return is a continuous 15–25° descent. The #689 sweep keeps the highest reachable start per stop. The mapped-road gap starts at that stop. It establishes neither legal rights nor winter access. Every native measurement uses verified 1 m lidar with a 3 m aligned analysis grid. The source frame digest is checked before using the relevant subset. The sweep digest identifies that subset. The two digests serve different purposes.

## Results

Valley recorded 2,347,093 stops across 12 layouts. All retained 132.2279052734375 m, a deficit of 17.7720947265625 m. The 16 Montana queue layouts contributed 2,073,868 stops. Twelve retained 144.5655517578125 m at 117.9667666482655 m from a mapped road. Four retained 142.9691162109375 m at 26.642392715857692 m. The exact gaps are 5.4344482421875 and 7.0308837890625 m. Ranks 72 and 73 also miss capacity. Fourteen layouts triggered a search, including two already at five lots.

The 251 parent-to-extension comparisons include 74 references to measured layouts and 177 unmeasured choices. Different parents can reach the same footprint. The [three- and four-lot Ravalli comparisons](ravalli.md) both reach 163.6060791015625 m. Both remain held, including 142.48215089948712 m of mapped conservation easement along the descent.

All four grid digests matched. There were zero differences across 58,609,953 source-pixel comparisons including MT96. The meters recorded 387,924,068 bytes with a minimum sampled free space of 15,070,113,792 bytes.

## Same-block search

The [frozen neighbor ledger](../mtqueue111/neighbours.json), [outer ring](../mtqueue111/outer.json), [original edge](../mtqueue111/original.json), parcel flags and retained polygons come from #701. The comparison is limited to that documented block. Each addition requires the same opaque recorded block and a positive shared edge on the retained outlines. A point contact, agent, mailing similarity or an unverified record cannot extend a layout. Each union has its own snow floor. A smaller layout remains available even if an addition scores worse.

A single return, supported vertical or relief deficit over 5 m through 10 m, or a single mapped-road excess through 250 m, triggers the search. A layout already at five lots has no room to expand. We enumerate connected choices up to five lots, link existing results, then prioritize the fewest lots adding the known high point with direct resort checks on every parcel. Unmeasured additions remain queued separately. References to numbers in blocks.json identify Montana ranks. Extension numbers refer to #701. Local labels are scoped to this report.

The retained high parcel follows #668. The PAD overlap measures 10.718752540052323 m deep and 10.7351879589427 m wide and is removed. The state overlap measures 0.11476901089714026 m deep and 0.11480006875434305 m wide. The SMA overlap measures 4.970214561283601 m deep and 4.948211198958717 m wide. Neither smaller source independently removes land. The easement is an overlay and never cuts the terrain.

## Calibration and limits

Sweet Grass reproduced the three-lot benchmark with M1 in S2 and S2-P, 2236.420707153126 m floor, 482.558837890625 m return and 804.4054647218741 m vertical with steep review. Yellowstone Club was excluded last. MT96 reproduced 157.9189453125 m at 784.0867941459047 m. The control file matched [the original](../idwa110/controls.json) exactly. No changes to gates, tiers, claims, discretion decisions or scores. M1b and #411 remain off.

## Replay

Use the project Python environment with scripts on PYTHONPATH, a fresh SNOW_NEIGHBOUR_WORK scratch path and the pinned commits available. Copy the shared Sweet Grass calibration cache to cal under that root. Preserve shared originals. The Valley and Montana stages can each use disjoint IDWA_INDEX values from zero to IDWA_WORKERS minus one. Use a single worker for the final two comparisons.

```sh
root="$SNOW_NEIGHBOUR_WORK"
for suffix in "" mt Valley retry; do
  mkdir -p "$root$suffix"
  echo 0 > "$root$suffix/bytes"
done
PYTHONPATH=scripts:data/gate76d:data/s2p90 python -c 'import os, calibrate90 as c; c.cal.W=c.Path(os.environ["SNOW_NEIGHBOUR_WORK"])/"cal"; c.cal.DOC=c.cal.W; c.run()' > "$root/cal.log"
SNOW_NEIGHBOUR_WORK="${root}mt" python scripts/snowrecon_idwa110.py acquire
python scripts/snowrecon_idwa111.py controls
SNOW_NEIGHBOUR_WORK="${root}Valley" python scripts/snowrecon_queue112.py valley measure
if grep -q 504 "${root}Valley/catalog"; then
  SNOW_NEIGHBOUR_WORK="${root}retry" python scripts/snowrecon_queue112.py retry
fi
python scripts/snowrecon_queue112.py finish_valley prepare trips montana extensions montana publish evidence
env -u PYTHONPATH -u SNOW_NEIGHBOUR_WORK python -m pytest -q tests/test_queue112.py tests/test_mtqueue111.py tests/test_report110.py tests/test_reach109.py tests/test_idwa111.py tests/test_idwa110.py tests/test_c68.py tests/test_rescreen106.py tests/test_se103.py tests/test_edge102.py::test_permitted_slivers tests/test_corners97.py::test_sweet_grass_corner tests/test_corners97.py::test_frozen_inputs tests/test_king101.py tests/test_eor100.py tests/test_id98.py tests/test_id95.py tests/test_ranges79.py tests/test_coverage88.py tests/test_private90.py tests/test_union90.py tests/test_warners96.py tests/test_search_gate2.py tests/test_regate74.py tests/test_blocks_ut_nv_id.py::test_replay_claims_and_budget tests/test_us72.py data/s2p90/test_private.py data/gate76d/test_module.py tests/test_wa_lpc_pdal.py::test_ground_and_controls tests/test_or3_wa_native.py::test_two_control_gate tests/test_lidar69.py::test_closure_and_gates --tb=short && node tests/queue112_browser.cjs && node tests/idwa111_browser.cjs && node tests/idwa110_browser.cjs && node tests/c68_browser.cjs && node tests/se103_browser.cjs && node tests/rescreen106_browser.cjs && python scripts/check_snowrecon_story.py
```
