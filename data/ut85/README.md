# Utah returns and revised floors · v20.85

[Phone cards](../../docs/snowrecon_us/ut85/index.html) · [Floor comparison](compare.json.gz) · [Route, contact and lidar ledger](review.json)

## Supervisor attention

**Two Morgan layouts lose qualifying vertical** in the comparison. The pair 00-0000-2111 + 00-0000-2129 and that pair with 00-0000-2103 each have a high point of 2401.916015625 m. The recorded return stays 196.0751953125 m. Replacing the parent floor of 2218.84071676597 m with the footprint floor of 2260.161513643619 m reduces supported vertical from 183.07529885903023 to 141.75450198138105 m. Both are 8.24549801861895 m below the 150 m requirement, beyond discretion. Published verdicts, tiers, scores and claims remain unchanged.

## Compare-only replay

At #600 commit 8b5eae4feccb5676c208076ea9bf92a5b7fe8e91, 1,595 rows in docs/snowrecon_us/audit82/audit.json have replay_status. Utah has 1,197 (711 Weber, 476 Wasatch, eight Morgan, two Summit). Nevada and Alaska have zero. 1,195 unchanged, two pass_to_fail, zero fail_to_pass_candidate, to_floor_near_miss, to_no_R0_floor or to_M1_discretion. The unchanged group comprises 773 terrain failures, 409 discretion reviews, 11 historical terrain passes and two steep reviews. None changes published state.

- Each old station list is keyed by exact parent floor in historical. The cached UT71 station catalogue gives one consistent membership for each of six earlier heights and agrees with the recorded counts. The new fit is recomputed from the UGRC union and checked against #600 on n, r², floor and status. No grid floor decides eligibility.
- Use the exact historical layout and floor key from blocks_ut_nv_id/layouts.json and high point from corners.json. For the two block_meagher/retries.json rows the old supported vertical is below relief, so adding it to the old floor recovers the high point. Require the earlier vertical to reproduce exactly before applying the new floor. Vertical is capped by raw relief. Hold the observed terrain, ski acreage and capacity fixed for this sensitivity comparison. No new lidar or capacity claim follows from it.
- Exclusions are outside the 1,197. See [#596](../ut81/review.json) for the 11 Utah M1 sets, Weber rank 57 and pair, the four Powder neighbours, and Cache 16-014-0002 with all ten lots and 30 extensions. No discretion item is a candidate.

## Utah parcel search

| Range group | Retained | Off public | Replaced | All lookups | New anchors | Layouts | Measured |
|---|---:|---:|---:|---:|---:|---:|---:|
| Wasatch / Bear River | 40 | 11 | 10 | 21 | 9 | 47 | 13 |
| Uintas | 40 | 2 | 0 | 2 | 1 | 1 | 0 |
| Wasatch Plateau / Tushars / Markagunt-Aquarius | 40 | 2 | 1 | 3 | 0 | 0 | 0 |
| La Sal / Abajo | 40 | 3 | 1 | 4 | 1 | 1 | 0 |

Use #576 terminal leaders retained by r_p90, sorted by return × r_median. Exclude local ledger hits, earlier probes and [#584's 40](../nv78/UT.json.gz). County grouping follows the source tile. Assign Summit to the group with the closest other county to the trace. Full UGRC queries use the #584 bottom-off-public or ≥50% off-public rule on PAD-US fee geometry. A large envelope exceeded the service limit, so its individual traces were queried directly.

The ledger keeps all 172 traces with exact references and mapped fractions. Replace the 12 with prior intersections, while preserving fresh parcels on mixed traces (Weber 221870001 and Summit CD-762). The anchor column includes these two. Prior references include [UT71](../ut71/ledger.json.gz), [citations](../gate74d/citations.json), gate74d and gate76d lot ledgers, nv78 lots, #600 replay and the Cache exclusion. No previously recorded lot is measured again.

- 20 lots including additions, 165 neighbour observations. Enumerate connected one-to-three-lot options using in-memory equality. Keep singletons. All three public layers must clear on each lot. An overlap above 5 m ends that check. Preserve original shared edges when the cut area is zero. Four multipart options remain disconnected. The two Summit lots and one Grand lot have PAD-US widths 11.136369996207899, 17.96584077660863 and 14.866033728322092 m respectively. These are also the only lots touching a mapped national forest, BLM or state trust edge within 5 m. Nearest eligible gap is 9.41262482635767 m. No qualifying high corner.
- Both Summit diagnostics have n=30 and r² 0.39790288109729294, below 0.4. Six [prior Wasatch records](../gate74d/ranks.json) at 0.39002026540032825 or 0.39868276924190077 remain near misses. Grand has two stations. No alternate fit is used.
- Keep eight eligible singleton checks and prioritize connected pairs and trios by anchor rank, largest footprint per anchor and size, then distinct blocks before repeats. 27 qualified layouts await a later lidar batch. Of 15 selected, 13 have complete native USGS windows and fail. Six clear the return threshold but miss three days of capacity. The strongest capacity among those six is 2.653976485915334 days. Steepness alone disqualifies none. Weber 070980003 alone and with 070980004 lack 148935 and 192778 centres. TNM supplied no additional project. The only UGRC alternative is 50 cm and excluded.
- Rule 10 used operating-area distances, 82 Weber controls, the confirmed Cache reference, operating and development terms, Utah IRS classification (13,283 rows) and UGRC subdivision, building and value indicators. Weber 220060005 matches both confirmed fields and stays excluded. Missing fields are unknown. Summit county returned HTTP 404. Grand has no comparable identity in the checked sources. No Davis or Iron assessor retry. No unresolved affiliation is cleared. The seven travel distances are in km. Rule 7 remains a handoff for any future qualifying site.

## Replay

Use the #584 geospatial environment, appending data/ut81 and data/ut85 to PYTHONPATH. Run from the repository root. Start the live scripts in data/ut85 with floors85, next85, lots85, fill85, ring85, screen85, then call ring85.weber(), native85, backup85, edge85 and publish85. Use the pinned Git object for the comparison. Metered scratch is confined to .west/ut85. Shared layers and tiles are read in place. Source data can change.

For offline checks run pytest on data/ut85, data/nv83, data/ut81, data/nv78, data/gate76d, tests/test_search_gate2.py, tests/test_regate74.py and tests/test_id74.py. Run node tests/ut85_browser.cjs for both widths. Cached data/gate76d/calibrate.py reproduced Sweet Grass and Yellowstone Club in both modes.
