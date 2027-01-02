# Wyoming and Utah · five-station recovery

**No terrain-clear extension.** All 299 original footprints still have five stations within 60 km. Four merited an adjacency check. Three had no further verified lot and one addition failed the site-role test. No floor was recovered. No new lidar window, package, photo assignment or lead resulted.

| Source | Original sites | Sixth station, km | Terrain screen retained | Below threshold |
| --- | ---: | --- | ---: | ---: |
| Teton, WY · #681 / #688 | 259 | 61.924480741523425–62.02696297551882 | 3 | 256 |
| Earlier Teton single · #674 / #681 | 1 | 61.81129053143425 | 1 | 0 |
| UT parcel register · #557 carried into #571 | 39 | 60.00576536390603–60.77742220261449 | 0 | 39 |

[Population](population.json) retains each original, its source, the seven nearest qualifying USS stations, distances, true bearings, R0 fit and reason. The station arrays start at the nearest station. Station centroids are latitude then longitude. Viewer points use longitude then latitude. Distances use the pinned snowline function and bearings use WGS84. The cached replay matched every original n, r² and null floor. No radius change or sensitivity fit enters the decision.

Wyoming was replayed first. The corrected #674 footprints retain permitted narrow overlaps. The Utah register includes the 39 site centroids as a conservative check even though they predate the later Utah ledgers. The 1,877 five-station grid hints are not parcel layouts. The later Utah ledgers through #745 added no distinct five-station sites. Weak r² alone does not enter this population. Carbon, the frozen packages and the standing resort exclusions are outside the search.

## Terrain and edges

The sixth station must be within 65 km. Retain calibrated P90 ≥130 m or archived native return ≥140 m. Wyoming uses the #681 drop and #571 calibration. [Utah estimates](terrain.json) use the full cached parcel footprints on 10 m #571 grids without a floor or mask cut. Washington AV-2169-A-1 was highest at 44.33742990320957 m P90. Estimates only rank sites.

| Wyoming footprint | Archived native return, m | Extension outcome |
| --- | ---: | --- |
| 41171510003300 | 159.459716796875 | no_layout |
| 41171520003000 | 109.418701171875 | no_layout |
| 41171510003100 | 95.8763427734375 | centroid_only |
| 41171510003100 + 41171520003600 | 95.8763427734375 | no_layout beyond pair |

[Extensions](extensions.json) includes every cached #661 ring contact for these components. The largest connected verified component has two lots. The only addition shares 184.61670663619242 m and its already measured pair has its own archived centroid. The shift is 25.016094584623005 m. Station six moved from 62.00969767716871 to 61.98757035567857 km, station seven from 65.41062019963205 to 65.38892559607964 km. Both fits have n = 5, r² = 0.9895205550133657 and no floor. Return, relief (409.6949462890625 m) and road distance (0 m) are unchanged.

R0 vertical and capacity remain unknown. The #681 machine-readable cards give 0.2488734807697213 and 0.250529483018189 diagnostic days for single and pair respectively. The #681 README reverses them. Neither figure establishes a capacity role under R0. There is no verified contribution justifying the addition. Keep both originals. No discretion applies. Built and value flags, steep exposure, travel and route clearance for all four are carried from the archived cards. Resort control, title, winter access and sale status remain unresolved.

## Weber cache

[Coverage](coverage.json) checks cached SGID and the #571 index. B04 has only 1338388.9061644436 m² raw for 160040001 against 2568818.109737948 m² previously retained. B05's 170910035 is available. Both sources lack 160010004 and 170910027. The full B04 anchor, both pairs and both extension rings remain open. No parcel requests.

## Replay

Use the existing SnowRecon Python environment with scripts, the prior Utah lane dependencies and data/ut119 on PYTHONPATH. Run sources119.py for the inventory, recovery119.py for cached stations, data/s2p90/calibrate90.py for the 70 fit hashes and both benchmark modes, then terrain119.py, layouts119.py and report119.py. Finish with disk.cleanup("end") from recovery119. The [disk log](disk.json) records marker-checked cleanup and zero data requests. No raster is published.

Run pytest on data/ut119, the prior Utah controls and tests/test_dossier_privacy.py, then node tests/ut119_browser.cjs. The test follows the dossier bar into Plot Swipe at 390 px. The pre-existing full browser sweep stops at the missing Japan r16 bar. Japan, gate code, scoring and workflows are unchanged.
