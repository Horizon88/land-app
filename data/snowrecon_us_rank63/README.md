# Adams 157 and 23 non-Montana ranks · 2026-12-31

**Adams remains on hold.** The two layouts below are comparisons on the existing card. Neither replaces its original lot set. The county shows a single company/LLC mailing block with no improvement or high-value flag on these lots. Record title is unknown. In #508 there was no exact name or complete mailing tuple match against the reference parcels or 272 selected Idaho organizations.

The nearest mapped operating footprint is 5,789.21341724992 m away. OpenSkiMap can trigger an exclusion but cannot clear a lot. The county parcel service returned neither subdivision field populated on any of the three lots. County GIS, Planning and Zoning and the nine catalogue results did not establish zoning, PUD or recorded plat status. A built-out resort subdivision requires both a recorded subdivision and a resort link. The two off-EDW catalogue searches (14 ski permit and 11 special use results) produced no applicable official Payette permit polygon. Idaho SOS returned a challenge on the sole request. Development affiliation remains unchecked. See handoff.json for the batch and adams.md for the single unsent draft.

## Layout evidence

The pair is RP17N02E030800 + RP17N02E040001. The triple adds RP17N02E090001. The 1 m measurements from #508 have a 170.1595458984375 m return, clear cat and return lines, and 200 m² of terrain exposure above the return on each layout. This is terrain evidence only, without an avalanche forecast.

| Layout | Days | Above 35° | Longest run (m) | NCED (maximum) | PAD-US |
|---|---:|---:|---:|---:|---:|
| Pair | 3.0761443313877455 | 0.8679013650334682% | 34.45584412271571 | 1.3968666793383655% | 1.3922079918869215% |
| Triple | 5.91919365972657 | 1.7576250209338327% | 59.18376618407356 | 2.153601306003266% | 2.148799177399572% |

The conservation layers overlap. Use the maximum and retain the #432 label `not_verifiable` because there is no verified Idaho statewide layer. See sites.json for the clipped maps, crossing chains, source URLs and the seven travel fields recalculated from each union and matched to #508.

- Historic MLRS sales intersect the three lots in 5, 8 and 9 records respectively. Counts are per lot. No MLRS acquisition or exchange project in the 2020 USFS NEPA archive intersected. The IDL ownership layer touches the added lot over 115.9507845135505 m² to a depth of 0.18478459608510892 m. #508 excludes the strip. GLO returned HTTP 401. IDL's website timed out. Deeds were `not_available_public` via the [county recorder](https://www.co.adams.id.us/departments/clerk-auditor-recorder). Exchange, trust and deed limits remain unknown.
- Both layouts meet the mapped road. The 13,108.094173913747 m approach to the highway crosses 10,879.588176865216 m private, 351.3337654023759 m USFS and 1,877.1722316461526 m unknown land. None of the 40 crossing pieces has a mapped MLRS right of way. One ITD reporting and two local inventory features intersect the route. Idaho 511 and the county winter page did not establish through maintenance. The static USFS MVUM download timed out. Winter and legal access are unknown.
- No matches within 250 m in the four dated listing inputs. Coverage is partial and sale status unknown.

## Ranks 211–260 outside Montana

The frozen b9b95575 replay selects 23 rows. All have station counts and r² (undefined with one station at 243). Of 22 without an R0 floor, 17 have fewer than six stations and five fail the fit with six or more. No fallback floor. All 23 were compared with operating polygons and buffered orphan runs/lifts before terrain measurement. The nearest, rank 211, is only 5.971329539058793 m away. Official boundaries and affiliations remain unresolved. No promotion.

The RP59/RP61 comparison covers 35 pairs. Rank 213 shares 5.0866843343153585 m with RP61N01W170000A. Rank 257 touches RP61N02W130000A only at a corner. Ownership grouping is unknown for both. Neither prior lot was measured.

Only Cowlitz 259 (EV2701001 + EV3401001) qualifies with nine stations and r² 0.6486333614984489. County service 499 left affiliation, improvements, value and owner grouping unknown. The state geometry ledger includes both lots and eight neighbours. Neither parcel intersects public SMA or PAD-US land. The prior exact claim is no_lidar. Four native USGS products were verified, three contributed pixels, and all 3,955,507 required cells were covered. The return misses by 83.0531005859375 m. No PDAL, DOGAMI or alternate DEM was needed. No tiers, scores or claims changed.

## Verification

Run `node tests/rank63_replay.cjs --check`, `python -m pytest -q tests/test_rank63.py tests/test_rank61.py` and `node tests/rank63_browser.cjs` with Playwright and Chrome. Browser checks cover Keep, Pass and pin persistence at 390 and 1280 px. The snapshot builder reads private scratch files via INLAND_WORK. It does not automatically repeat acquisition or the challenged query. The committed tests operate offline. sources.json records 759,743,541 bytes including the query meters, native pixel checks and free disk observations. The run retained over 35 GiB free and preserved the shared tiles.
