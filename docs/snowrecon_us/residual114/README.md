# Montana residual checks and Oregon coverage

[Phone view](index.html) · [Trail evidence](review.json) · [Six rows](resolution.json) · [Native stops and routes](layouts.json) · [Oregon retries](oregon.json) · [Transfer audit](audit.json)

1 January 2027 · Follow-up to [the 42-row review](../queue113/index.html). Five native checks, no expansion trigger or discretion case. No score, tier, claim or final disposition changed.

## Rank 4 remains unresolved

The OpenSkiMap trigger is [Ralph’s Outlook](https://openskimap.org/?obj=344584d794ab7d44b7835fa389857fac8ac88aef), an operating classic and skating trail. In EPSG 32612 its centerline crosses M31 for 307.5134723240649 m. Both [source way A](https://www.openstreetmap.org/way/371296766) and [source way B](https://www.openstreetmap.org/way/371296758) list the LoneMountain network and open status. Neither identifies a legal operator. The network’s Nordic hub returned HTTP 403 and was left alone. No direct recorded match, building, high value or subdivision flag was found. Indirect control remains unknown.

The unnamed Nordic point 971.3288404185757 m away does not define an operating boundary. The nearest operating polygon is Big Sky Resort at 3159.603293215316 m. The nearest lift is Lone Moose Triple at 3748.5746473230693 m with 0 m inside. Three [ArcGIS catalog](https://www.arcgis.com/sharing/rest/search) searches for ski special uses, USFS special uses and Big Sky Nordic services returned 4, 23 and 1 items. None identified an applicable permit polygon. The local result was a Spanish Peaks 2022–23 trail map. Permit coverage is unknown. The crossing prevents an adjacency clearance. The earlier 125.838134765625 m return remains 24.161865234375 m short.

## Six outstanding layouts

The fresh per-parcel comparisons reproduce the recorded groups in #712. Only opaque labels are retained here. Each region uses one set of lot outlines. Public sources are applied separately under #668, keeping overlaps through 5 m and trimming larger ones by depth or width. No easement was removed.

* Rank 5 remains unresolved after one HTTP 504. The prior verified frame misses 1254020.2320306138 m² of the buffered footprint. No substitute surface was used.
* Ranks 16 and 17 remain disconnected. The M11/M33 intersection measures 0.06683871843419245 m² with 0 m of shared edge. Neither three-lot union was measured.
* Ranks 31–33 mix two records. M17 and M18 share 1194.1797364580482 m and retain the rank 30 result of 131.9296875 m at 451.24924680798347 m from a mapped road. The other record includes M19, M20 and M21. M19 shares 0 m of edge with either neighbor. Its two pieces were measured independently. M20 and M21 share 1591.241798620788 m. Each was checked alone and together. The pair and M21 each return 122.1058349609375 m. Both starts are 116.265463275701 m below the local floor.

Three native 1 m window hashes matched. The five #689 sweeps count stops within layouts, including overlaps. The original operating checks cover every subset. Each new layout has a separate snow fit and travel calculation. Steep sections are warnings. A single return, relief or vertical shortfall through 5 m can enter M1 review only at or above the floor. Capacity, roads and multiple misses never receive discretion. Legal access, winter service, title, deed limits, easements, sale status and indirect affiliations remain unresolved.

## Oregon 11–22

One TNM products query per original layout in [the earlier order](../warners96/index.html). Rows 11, 12 and 14 returned only the previously measured WA_FEMAHQ_2018_D18 tile, with zero valid cells on those layouts. Nine queries returned HTTP 504. All twelve remain pending. No new USGS tile qualified and DOGAMI still lacks two valid controls. No Oregon terrain replay.

## Reproduction

Use the project Python environment, scripts on PYTHONPATH, a fresh SNOW_NEIGHBOUR_WORK and a copy of the shared Sweet Grass calibration cache under cal. Keep the original cache intact. The dated snapshot checks halt if coverage or records change. The Nordic hub is excluded from replay after its denial. The calibration checks both modes, the benchmark trio and the club exclusion. MT96 is replayed. Ravalli and Broadwater use frozen figures.

```sh
root="$SNOW_NEIGHBOUR_WORK"
mkdir -p "$root" "${root}mt"
echo 0 > "${root}mt/bytes"
PYTHONPATH=scripts:data/gate76d:data/s2p90 python -c 'import os, calibrate90 as c; c.cal.W=c.Path(os.environ["SNOW_NEIGHBOUR_WORK"])/"cal"; c.cal.DOC=c.cal.W; c.run()' > "$root/cal.log"
SNOW_NEIGHBOUR_WORK="${root}mt" python scripts/snowrecon_idwa110.py acquire
python scripts/snowrecon_idwa111.py controls
python scripts/snowrecon_residual114.py prepare permits review acquire splits mt oregon publish
env -u PYTHONPATH -u SNOW_NEIGHBOUR_WORK python -m pytest -q tests/test_residual114.py tests/test_queue113.py tests/test_ravalli112.py tests/test_mtfinish.py tests/test_queue112.py tests/test_mtqueue111.py tests/test_report110.py tests/test_reach109.py tests/test_idwa111.py tests/test_idwa110.py tests/test_c68.py tests/test_rescreen106.py tests/test_se103.py tests/test_edge102.py::test_permitted_slivers tests/test_corners97.py::test_sweet_grass_corner tests/test_corners97.py::test_frozen_inputs tests/test_king101.py tests/test_eor100.py tests/test_id98.py tests/test_id95.py tests/test_ranges79.py tests/test_coverage88.py tests/test_private90.py tests/test_union90.py tests/test_warners96.py tests/test_search_gate2.py tests/test_regate74.py tests/test_blocks_ut_nv_id.py::test_replay_claims_and_budget tests/test_us72.py data/s2p90/test_private.py data/gate76d/test_module.py tests/test_wa_lpc_pdal.py::test_ground_and_controls tests/test_or3_wa_native.py::test_two_control_gate tests/test_lidar69.py::test_closure_and_gates --tb=short && node tests/residual114_browser.cjs && node tests/queue113_browser.cjs && node tests/queue112_browser.cjs && node tests/idwa111_browser.cjs && node tests/idwa110_browser.cjs && node tests/c68_browser.cjs && node tests/se103_browser.cjs && node tests/rescreen106_browser.cjs && python scripts/check_snowrecon_story.py
```
