# Which measurements Plot Swipe scores

The score, its short assessment and the current card summary use the selected option’s resolved facts. A saved survey, original gate decision, lift endpoints and mapped plot relief are historical or contextual evidence. They can differ from usable skiing vertical. A measured zero is known. An absent measurement earns zero points and adds its weight to the possible ceiling. The weights and thresholds in [the scoring module](snowrecon_lands.js) are unchanged.

## Priority by field

* **Vertical** uses an exact-layout lidar drop above the local floor, including fully covered Honshu DEM1A footprints whose updated floor passes. Next comes V2 routed drop where the base clears the active floor. Otherwise use measured above-floor vertical, a snow-clipped local pod or relief where the floor clears. Do not substitute gross relief for an unknown above-floor value.
* **Continuous return** uses a measured downhill 15–25° path. Prefer the exact lidar layout, including the Honshu survey’s 30 m chord descent or the longest consecutive in-band section of a Japanese natural route. Next use the V2 route, then an older continuous measurement such as a US segment descent. A connected slope patch, a graded track and a whole path containing off-pitch sections cannot earn this credit. Retain a patch as context only. A lidar patch is still a patch.
* **Road** uses the layout audit or the nearest mapped eligible line to the filled plot. A road crossing or wholly inside the plot measures zero. The vehicle-route start may be elsewhere. Public rights, winter service and plowing remain unverified.
* **Fresh tracks** uses same-layout US lidar days from the active private model before earlier screens. These already assume four riders and six laps daily. Do not scale them again. Japan’s tier-zero V2 capacity uses twelve riders and scales by 12/4. A lidar terrain profile by itself is no evidence of lidar capacity. No separate same-layout lidar capacity replacement was available for the Japan examples.
* **Steepness** uses the exact lidar layout first, then the matched V2 terrain share over 35°, then older terrain data. Resolve 15–35° area, share over 35° and longest sustained run independently. Never substitute percentages for metres, corridor percentages for lot percentages or 15–25° for 15–35°.

A source wins on definition and identity, regardless of whether its value is higher. Exact US lidar failures and updated measurements for the existing road and return gates can change eligibility. A weakened survey with a discretionary shortfall is distinct from a failed survey. Existing forest, operating resort, club, steep-route avoidance and conditional review rules still apply. No evidence of a continuous path means unknown for scoring, without adding a new hard block. Historical gate results remain available. Cross-list rankings group the visible land leaders again by country using the same direct anchor rule as PR #409.

## Roads and tracks

The historical nearest-road screen in scripts/snowrecon_context.py accepts a closer track after road_ok filters restricted access. scripts/snowrecon_merge.py keeps that result. The separate vehicle route generator excludes tracks. Its start is for vehicle routing. Plot Swipe retains track eligibility on the original context lists, labels tracks, and preserves the existing road-only set on route-only lists. Dedicated layout audits keep their own mapped network.

scripts/snowrecon_score_roads.py uses the same local metre projection as the route generator. Full OSM lines win over simplified display geometry. For Hokkaido, run `python3 scripts/snowrecon_score_roads.py hokkaido.osm.pbf` with the December 25, 2026 extract. Its SHA-256 and the winning way IDs are recorded in snowrecon_score_roads.json. Map data © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright). Other regions use the saved context line where available. The local Tohoku extract was incomplete and excluded. With no line, a published eligible road point is measured against the area and labelled as a fallback. It may overstate the distance. A missing point and line leave only the labelled old estimate, or unknown. Historical vehicle paths and cat-route metrics were not regenerated.

| Plot | Old point to edge | Saved line to area | Regional map to area | Winning OSM way |
|---|---:|---:|---:|---|
| PF-193 | 1,153 | 0 | 0 | 156486142 |
| W4-01 | 1,055 | 7 | 0 | 160127810, track |
| E01-02 | 774 | 39 | 0 | 115311638 |
| W1-01 | 565 | 18 | 0 | 226177190 |
| PF-221 | 509 | 2 | 5 | 364276735 |
| E01-04 | 296 | 11 | 0 | 160697767, track |

Distances are rounded metres. PF-221’s 2 m came from a simplified display line. W7-01, W1-04, HR1-16, HON-003 and HON-005 all measure zero. B3-01’s previous 548 m measures a specific context point. Full OSM shows a residential road about 4 m away and an eligible mapped track inside the plot. Neither proves legal or winter access.

### Montana

All ten newly road-blocked options that had been eligible on c375d114 now clear the road check. Eight still miss the continuous return threshold. Two of the original tracks were beyond zero. The distances below compare the vehicle route start on a8386660 with the restored context line.

| ID | Vehicle start m | Track m | Remaining failure |
|---|---:|---:|---|
| MT-O17 | 1342 | 0 | return |
| MT-O49 | 3783 | 0 | return |
| MT-O107 | 1092 | 0 | return |
| MT-O120 | 2462 | 827 | return |
| MT-O136 | 5522 | 0 | return |
| MT-O160 | 1649 | 0 | return |
| MT-O163 | 1099 | 0 | return |
| MT-O184 | 1093 | 127 | none |
| MT-O196 | 2151 | 0 | return |
| MT-O217 | 1656 | 0 | none |

### Lidar decisions

Use the published exact-layout verdict. A failed check has its measured value, cutoff and shortfall. An explicit steep review can waive the steep-only failure when the cat and ski routes avoid it. Discretion stays separate. A lidar measurement without a complete verdict is marked separately from both a pass and a site without a check. Failed lidar checks remain visible at the end even when originally rejected. The rejected-only filter retains its original membership. Independent blocks still apply. The Warners WEC-41017-1710000000103 record has no usable lidar coverage in the pending-west audit. Its vertical and return are the USGS 3DEP screen on a 20 m grid. Its road comes from TIGER/Line.

Sweet Grass uses the connected layout with exactly the same lot set in the close-out audit, including its mapped road and lidar cat efficiency. Ten option IDs match. The East and South single lots do not inherit a combined verdict. Base + East is the recommended road layout. The three-lot option retains its own measurements and steep review. Neither road distance nor a lidar pass establishes an easement or winter access.

## What changed in the Japan examples

In scripts/snowrecon_terrain.py, diagnose labels edge-connected cells in the 15–25° slope band. The largest high-to-low elevation span in one component can include a saddle or a climb. The default pixel median in scripts/snowrecon_lidar.py repeats that definition on multiple grids. In contrast, the December 23 V2 terrain model traverses directed edges in the pitch band from a selected base. Reversing the path gives a continuous descent. Its route_drop_m measures the common reachable skiing and vehicle drop. scripts/snowrecon_west.py exports those two measures as return_m and drop. scripts/snowrecon_route_layers.py measures consecutive pitch on natural paths in 10 m intervals. This single-route test is stricter than the 30 m steepest-descent chords used in US screens. The unchanged scales cannot eliminate that difference.

* **B3-06** has 302 m gross relief, a 294 m local pod and a 294 m connected span. V2 gives 56.9 m routed vertical and 34.7 m continuous return. The score falls from 70.7 to 57.0.
* **B3-01** has 318 m gross relief and a 299 m connected span. V2 gives 195.2 m routed vertical and a measured 0 m continuous return. The full OSM track (way 1169864294) intersects the current plot, giving 0 m. See nearest_road in scripts/snowrecon_context.py and road_record in scripts/snowrecon_routes.py. The score falls from 65.0 to 57.7. Both B3 sites miss the existing 150 m return check.
* **SR-OSA-B01, MP-01 and N44-04** have no V2 match in either the 116 matched records or the 58 western rows. The remaining section contains input metadata. Shortlist and exact-coordinate checks in the source candidates, plus route layers, route-scale calibration and candidate reviews, yielded no matching continuous descent. The respective 395, 354 and 388 m connected spans earn no points. Their verticals are older estimates. The ski area at SR-OSA-B01 is recorded as abandoned.
* **Akaigawa** has a 185.74 m median patch and 147.76 m overall natural route drop. Only 56.75 m is continuous in band. **Sweet Grass** remains a steep review. Its detailed parcel records are joined by ID, since the listing and survey order differ. An unmatched or ambiguous geometry receives a neutral outline number.

## Reproducing the audit

Run `python3 scripts/snowrecon_score_sources.py` from the repository root. This exports numerical inputs, public option IDs, source keys and failed checks. It skips shared evidence for other layouts. The default preserves the checked-in V2 shares. To refresh those too, pass the original V2 model directory used by snowrecon_west.py. The exporter checks the unique shortlist or exact-coordinate match against the published terrain tuple.

Run `node scripts/research_inventory.cjs --score-snapshot` on the baseline, PR head and unmodified main, using the new inventory script in each checkout, saving the JSON outside the repository. Run `python3 scripts/snowrecon_score_audit.py BEFORE.json AFTER.json MAIN.json` for the [per-list comparison](snowrecon_score_audit.md). Run `node scripts/research_inventory.cjs --lands --tabs` to check scoring, grouping and ranking and refresh the tab counts. The browser checks use local files and Playwright with Chrome.
