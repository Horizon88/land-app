# Montana · Final 42 layouts from #706

[Phone view](index.html) · [Ordered ledger](queue.json) · [Stop and route evidence](routes.json) · [Block search decisions](blocks.json) · [Grid checks](audit.json)

1 January 2027 · 28 native replays, 6 unresolved, 8 assigned to the Ravalli corridor search. The 30-layout cap left room for two more replays, but no remaining layout met both the parcel and grid requirements. No new terrain clearance, discretion case or expansion trigger. Existing scores, tiers, claims and final discretion records are unchanged.

## What the stops show

The 28 layouts yielded 2,494,254 endpoints counted within layouts. Only [rank 15](index.html#qualified-15) reached 150 m of continuous 15–25° descent within 1 km of a mapped road. All 317 such stops start below the layout’s snow floor. The longest descent measures 218.2061767578125 m and ends 214.05258886833423 m from a mapped road. Its start at 1934.6490478515625 m is 185.91955021579315 m below the six-station floor of 2120.5685980673557 m. The floor applies to the start. We did not clip the descent or require its bottom to be above the floor.

Sixteen layouts have qualified own-footprint fits. Of those outside rank 15, rank 30 has the longest return at 131.9296875 m, 18.0703125 m short. It also lacks capacity. On ranks 36–46 (seven stations, r² 0.3415782766857998) and 74 (seven stations, r² 0.2427386378958854), terrain measurements are diagnostic. Snow-supported vertical, capacity and above-floor stop counts remain unknown. No floor was borrowed. Rank 74 carries a building flag. Rank 4 intersects a mapped run or lift at 0 m and remains under operating land review. Indirect affiliation is unresolved.

Every measured layout has a trigger record. Expansion requires a single return, vertical or relief shortfall over 5 m through 10 m, or a single road overrun through 250 m. Ranks 6–9 miss supported vertical by 9.420461397670579 m but also miss the return by at least 54.857177734375 m. No road or capacity discretion was applied. A single vertical miss through 5 m would require M1 review. Cat and descent tracks on all 28 avoid sustained terrain over 35°. Steep share, maximum sustained run and native D8 exposure above the return remain visible. This is not an avalanche safety determination.

## Six unresolved rows

| Rank | Reason |
|---|---|
| 5 | Both matching archives stop inside the required extent. Including the 5 m buffer, 1254020.2320306138 m² lie outside the larger window. The wider historical corner source lacks a reference digest. |
| 31, 32, 33 | Each combines two different recorded blocks. The smaller rank 30 remains visible. |
| 17, 16 | M11 and M33 have 0 m of shared edge and 0.06683871843419245 m² of overlap. Both outlines are retained. The overlap alone does not establish a shared edge. |

The [input order and opaque labels](../queue112/montana.json) are frozen. Ranks 47, 60, 48, 50, 53, 61, 64 and 67 share lots with the Q6 corridor and are excluded by ID. Ranks 51, 56 and 70 and their high-parcel variants were already outside the queue. The seven tied chain ranks 83–85 and 87–90 and the 91–165 split are absent. Rank 86 belongs to the separate MT-O19 window at priority 83 in the original inventory. Its return and rank 75’s are both 121.9361572265625 m. We did not use the chain composite.

## Evidence

The 31 individual cadastral responses were compared in memory. Only complete matching records and positive shared edges qualify. The ledger includes opaque block labels, per-lot public-intersection depth and width by source, building and value flags, operator comparisons, mapped proximity and seven travel distances in km. The #668 policy retains overlaps through 5 m and trims only the larger intersections. No easement was removed from the route calculation. Deed and swap limits, easements, title, winter service, legal access, indirect control and availability remain unresolved. No package was warranted.

Thirteen 1 m frames and one archived 3 m analysis frame matched their respective digests. Each measured row identifies its reference hash. The sweep hash is for its local native subset. Ranks 6–9 use the [original forest-edge window](../fs-edge/mt/report.json) reconstructed directly from its two 1 m source tiles. Reproduction uses the archived 24 m acquisition and 15 m analysis buffers, with three cells removed at the upper/left edges and four at the lower/right edges. The 3 m digest must match before those exact analysis cells are used. Exposure uses the corresponding 1 m cells. Rank 10 uses the smaller verified exposure window. Against the earlier corner figures, ranks 6, 9 and 10 gained 0.0001220703125 m and ranks 7 and 8 lost 0.0001220703125 m. All other returns reproduced exactly.

The source meters recorded 283,001,278 bytes. Minimum sampled free space was 15,464,734,720 bytes. The calibrated S2 and S2-P controls with M1 retained Sweet Grass together at 2236.420707153126 m floor, 482.558837890625 m return and 804.4054647218741 m vertical with steep review. Yellowstone Club remained excluded last. MT96 replayed at 157.9189453125 m and 784.0867941459047 m to a mapped road. The frozen Ravalli control was checked at 163.6060791015625 m and 359.27110475571095 m without re-screening its parcels. M1b and #411 remain off.

## Replay

Use the project Python environment with scripts on PYTHONPATH, a fresh scratch root and a copy of the existing Sweet Grass calibration cache under cal. Keep the original shared tiles. The #689 and #702 commits must be locally available. Remove the run-specific copies after checking.

```sh
root="$SNOW_NEIGHBOUR_WORK"
mkdir -p "$root" "${root}mt"
echo 0 > "${root}mt/bytes"
PYTHONPATH=scripts:data/gate76d:data/s2p90 python -c 'import os, calibrate90 as c; c.cal.W=c.Path(os.environ["SNOW_NEIGHBOUR_WORK"])/"cal"; c.cal.DOC=c.cal.W; c.run()' > "$root/cal.log"
SNOW_NEIGHBOUR_WORK="${root}mt" python scripts/snowrecon_idwa110.py acquire
python scripts/snowrecon_idwa111.py controls
python scripts/snowrecon_queue113.py records masks
python scripts/snowrecon_queue113.py maps acquire southern travel run publish
env -u PYTHONPATH -u SNOW_NEIGHBOUR_WORK python -m pytest -q tests/test_queue113.py tests/test_ravalli112.py tests/test_mtfinish.py tests/test_queue112.py tests/test_mtqueue111.py tests/test_report110.py tests/test_reach109.py tests/test_idwa111.py tests/test_idwa110.py tests/test_c68.py tests/test_rescreen106.py tests/test_se103.py tests/test_edge102.py::test_permitted_slivers tests/test_corners97.py::test_sweet_grass_corner tests/test_corners97.py::test_frozen_inputs tests/test_king101.py tests/test_eor100.py tests/test_id98.py tests/test_id95.py tests/test_ranges79.py tests/test_coverage88.py tests/test_private90.py tests/test_union90.py tests/test_warners96.py tests/test_search_gate2.py tests/test_regate74.py tests/test_blocks_ut_nv_id.py::test_replay_claims_and_budget tests/test_us72.py data/s2p90/test_private.py data/gate76d/test_module.py tests/test_wa_lpc_pdal.py::test_ground_and_controls tests/test_or3_wa_native.py::test_two_control_gate tests/test_lidar69.py::test_closure_and_gates --tb=short && node tests/queue113_browser.cjs && node tests/queue112_browser.cjs && node tests/idwa111_browser.cjs && node tests/idwa110_browser.cjs && node tests/c68_browser.cjs && node tests/se103_browser.cjs && node tests/rescreen106_browser.cjs && python scripts/check_snowrecon_story.py
```
