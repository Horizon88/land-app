# Front and Castles station checks · 2 January 2027

**No verified lead.** Nine Front and three Castles blocks yielded 35 preliminary layouts. None reached six usable stations within 60 km. No native lidar was requested. These are layout-specific station results. Both ranges remain open.

## Wasatch 00-0009-9692

The county home page was reachable. Its [alternate county link](https://www.wasatchcounty.gov/281) returned HTTP 522. I could not establish a public, anonymous parcel lookup with suitable terms. Zero parcel requests, no join, no retry of the GIS viewer. The [earlier LIR check](../ut114/row.json) found two external geometry matches. [Ownership remains unverified](wasatch.json), sources exhausted on 2 January 2027. Reopen if the county viewer becomes reachable or LIR supplies an unambiguous key.

The archived 149.646240234375 m return remains 0.353759765625 m short. No label or new measurement. Rule 10 remains unresolved. Iron remains on M1 discretion review with a [156.27159620750564 m endpoint gap](../ut126/iron.json) and 722.2203438523787 m across another private block.

## Montana

[178 traces](ends.json) preserve every crossing, estimate and prior disposition from [#793](https://github.com/Horizon88/land-app/pull/793). [58 distinct parcel sets](blocks.json) include three reserved for Front ranks 78 and 176, two other previously screened sets, three overlapping a selected set and 38 pending beyond the cap. The twelve selected bases share no lots. With all previously qualified sets already screened or reserved, I prioritized station count, then calibrated median return, forest proximity and fewer lots.

[96 contacts](neighbors.json) use #793’s same-group comparisons and positive edges. The single DNRC query supplied 28 missing outlines using parcel IDs only. Intersections reproduced the archived crossing lengths to 0.00001 m. The [layout table](layouts.json) records each base and all subsets of its eligible adjoining lots through five lots. Each union is a single polygon. The geographic station prefilter precedes public-land trimming and native work. No mask, overlap or steepness exclusion was applied.

| Region | Bases | Layouts with five stations | Layouts with four stations |
| --- | ---: | ---: | ---: |
| Front | 9 | 24 | 6 |
| Castles | 3 | 5 | 0 |

Front rank 54 came closest. Its sixth station lies 60.045819332459004 km away, or 45.819332459004 m beyond the radius. The adjoining lot moves that distance to 60.163086416951096 km and carries none of the trace. No discretion applies to station count.

Upper, lower and return roles refer to the archived 10 m path. Road proxies mark possible gains in mapped reach only. No extra lot proved necessary for a native route, access or capacity, so none changes the governing footprint. Every expanded prefilter also falls short. Missing road coverage, winter rights, resort control, building and high-value checks remain unknown. No terrain-clear site triggered further diligence or a peak-photo report. [Travel distances](travel.json) are in km.

## Verification

[Controls](controls.json) retain the Sweet Grass trio and west’s centroid-only role on the selected route. Sweet Grass and Adams remain unresolved. [70 calibration hashes](calibration.json) match #811 byte for byte. No workflow, gate or scoring change.

The source snapshot is 5d16cd2c097b6900fd206252a0c29e125d554d46. The [meter](disk.json) records 177,537 bytes and cleanup. For offline verification use the existing Utah dependencies with pytest data/ut127 tests/test_dossier_privacy.py and node tests/ut127_browser.cjs. The tests use the frozen records and do not repeat source requests.
