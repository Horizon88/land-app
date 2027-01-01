# Idaho and Washington · Connected parcels and return stops

[Phone comparison](index.html) · [Block search](blocks.json) · [42-row queue](queue.json) · [Queue routes](stops.json) · [Grid identities and controls](audit.json)

**1 January 2027 · Partial coverage.** Neither named return improved. The two block searches tested 463,102 distinct stops counted within layouts. Road figures below start at the return endpoint. They measure proximity to mapped roads and confer no legal or winter access.

| Comparison | Return (m) | Road (m) | Supported vertical (m) | Capacity (days) |
|---|---:|---:|---:|---:|
| Idaho County I01, before and after | 143.8876953125 | 745.6646342638336 | 470.90462234279653 | 1.9063218493404563 |
| Kootenai K01 | 143.494384765625 | 258.6934603414505 | 131.92336151509176 | 0.8650121730043385 |
| K01 + K02 + K04 | 143.494384765625 | 258.6934603414505 | 261.45949432759176 | 3.3461190764081428 |
| K01 + K03 + K04 | 143.494384765625 | 258.6934603414505 | 404.69496796040426 | 3.235511785080404 |
| All four Kootenai lots | 143.494384765625 | 258.6934603414505 | 404.69496796040426 | 3.721012873682509 |

## Neighbor search

County records were compared in memory on each parcel and its immediate neighbors. Only the same nonempty recorded block and a positive shared edge allowed expansion. A shared mailing address or tax contact alone cannot establish ownership. The public ledger uses local labels. It retains points, gaps, overlap areas, shared lengths, built-on and high-value flags. The block labels do not imply verified title.

* Both Idaho County contacts match the block, but each shares 0 m of edge. I01 is 6.1123046875 m short and also below three days of capacity. It was checked explicitly even though it misses more than one gate. The cat and return tracks avoid sustained steep terrain. Exposure still requires review.
* Kootenai has 19 directed contacts across the four matching lots. Four other parcels touch the block. No outside contact qualified for expansion. K03 reaches 1724.868408203125 m, above K01's 1452.69384765625 m high point. None extends below K01's 1147.2286376953125 m low point. Every connected choice containing K01 was checked, including both three-lot options that reach capacity. None extended the continuous 15–25° return. All eight miss by 6.505615234375 m.
* [The earlier four-lot check](../recovery93/kootenai.json) measured 403.61513397602926 m supported vertical and 3.7280119576397963 days. This replay retains K03's accepted overlaps up to 3.055284254640406 m using #668. The earlier grid hash matches exactly. Original layout road distances and new endpoint distances are separate in the data.

## Queue

We took the [#691 inventory](../idwa110/inventory.json) in file order, filtering to the 42 rows marked “15-layout limit”. The first 30 are 17 Bear Lake and 13 Valley layouts. The other 12 Valley rows retain their original figures and the reason for deferral. All queued sites were in Idaho. The previous Washington replay and the contact-only and unverified records remain unchanged.

Across 5,521,294 stops counted within the 30 layouts, no return reached 150 m or entered the additional block-search band. All 30 reproduced their previous return. Twelve Bear Lake layouts measured 96.2393798828125 m and five measured 97.74267578125 m. All 13 Valley layouts measured 132.2279052734375 m, a shortfall of 17.7720947265625 m. No layout cleared terrain for a lead package. The 12 pending Valley layouts each retain a previous 132.2279052734375 m measurement and have no new stop verdict.

The original [Bear Lake neighbor ledger](../se103/neighbors.json) and [Valley groups](../king101/Front/contacts.json) provide positive-edge checks. Every rerun uses the original lot outline from one export per county. Each public source is evaluated independently on the original lot with the pinned permitted_footprint function. Width or depth over 5 m removes only that source's overlap. No rerun required a cut. Bear Lake's fresh WGS84 outlines give 138.4261265576929 m supported vertical versus 137.8677769483179 m in the earlier projected export. The prior and current results are both available.

Only a single return, supported vertical or relief miss above 5 m and at most 10 m, or a single road miss of at most 250 m, triggers another search. A clear cat route and descent keep steepness as a warning. No road or capacity discretion was used. Previously finalized discretion cases are untouched.

## Evidence and replay

The Valley catalog retry returned HTTP 200 and the same three USGS product URLs as #690. Every native source grid matched its prior digest. All 48,836,529 valid source-window pixel comparisons matched at 1 m, including the MT96 control. The meters recorded 321,297,061 bytes in total. Minimum sampled free space was 18,466,201,600 bytes.

The #689 sweep keeps the highest reachable start at every distinct stop on the aligned 3 m analysis grid derived from 1 m data. S4 uses only the layout's own R0. The pinned S2 and S2-P calibration retained the Sweet Grass trio at 2236.420707153126 m floor, 482.558837890625 m return and 804.4054647218741 m vertical with steep review. Yellowstone Club remained excluded last. MT96 reproduced 157.9189453125 m at 784.0867941459047 m. M1b and #411 remain off.

Operating-area, run and lift checks found no mapped trigger on the reruns. Indirect control and subdivision status remain unresolved. Travel distances cover the seven fields in km. Public road rights, winter service, title, land swaps, deed terms, easements, availability and avalanche safety remain unresolved. No changes to scoring, tiers or claims.

Use the project environment with scripts on PYTHONPATH and the pinned #689 commit available locally. Choose a fresh scratch root and stage a copy of the existing Sweet Grass calibration cache including grid.npz under cal. The suffixes below are separate scratch directories. After verification remove only these run-specific copies.

```sh
root="$SNOW_NEIGHBOUR_WORK"
for suffix in block mt Bear Valley; do
  mkdir -p "$root$suffix"
  echo 0 > "$root$suffix/bytes"
done
PYTHONPATH=scripts:data/gate76d:data/s2p90 python -c 'import os, calibrate90 as c; c.cal.W=c.Path(os.environ["SNOW_NEIGHBOUR_WORK"])/"cal"; c.cal.DOC=c.cal.W; c.run()' > "$root/cal.log"
SNOW_NEIGHBOUR_WORK="${root}mt" python scripts/snowrecon_idwa110.py acquire
python scripts/snowrecon_idwa111.py controls
SNOW_NEIGHBOUR_WORK="${root}block" python scripts/snowrecon_idwa111.py neighbors blocks measure
python scripts/snowrecon_idwa111.py compare
SNOW_NEIGHBOUR_WORK="${root}Bear" python scripts/snowrecon_idwa111.py parcels bear measure
SNOW_NEIGHBOUR_WORK="${root}Valley" python scripts/snowrecon_idwa111.py parcels valley measure
python scripts/snowrecon_idwa111.py publish evidence
env -u PYTHONPATH -u SNOW_NEIGHBOUR_WORK python -m pytest -q tests/test_idwa111.py tests/test_idwa110.py tests/test_c68.py tests/test_rescreen106.py tests/test_se103.py tests/test_edge102.py::test_permitted_slivers tests/test_corners97.py::test_sweet_grass_corner tests/test_corners97.py::test_frozen_inputs tests/test_king101.py tests/test_eor100.py tests/test_id98.py tests/test_id95.py tests/test_ranges79.py tests/test_coverage88.py tests/test_private90.py tests/test_union90.py tests/test_warners96.py tests/test_search_gate2.py tests/test_regate74.py tests/test_blocks_ut_nv_id.py::test_replay_claims_and_budget tests/test_us72.py data/s2p90/test_private.py data/gate76d/test_module.py tests/test_wa_lpc_pdal.py::test_ground_and_controls tests/test_or3_wa_native.py::test_two_control_gate tests/test_lidar69.py::test_closure_and_gates --tb=short && node tests/idwa111_browser.cjs && node tests/idwa110_browser.cjs && node tests/c68_browser.cjs && node tests/se103_browser.cjs && node tests/rescreen106_browser.cjs && python scripts/check_snowrecon_story.py
```
