# Pierce County follow-up and Utah DEM controls

## Pierce County · 2026-12-30

**Keep FSE-309-WA-180C68A6D254C193 pending lidar.** USGS returned partial King County coverage. A second check on the buffered footprint found 1,118,612 missing 3 m analysis cells. No confirmed layout triggered deeper due diligence. Ownership, deed and exchange limits, easements, winter road service and sale status are unknown. The original five-lot card retains its tier, map and Getting-there distances.

Of 25 one-to-three-lot combinations, 11 were disconnected. All five singles failed. Four of the 14 connected layouts cleared the 10 m screen with a 20-point steep penalty. The two-lot layout with the greatest measured return is **0819241000 + 0819241001**. This is a contiguity test only. Title and road rights remain unverified.

| Pierce lots | 10 m intermediate vertical (m) | Missing analysis cells after retry |
|---|---:|---:|
| 0819241000 + 0819241001 | 166.07575986466077 | 287575 |
| 0819131000 + 0819241001 | 161.44335810660664 | 338782 |
| 0819131000 + 0819241000 + 0819241001 | 166.0312830585417 | 554326 |
| 0819241000 + 0819241001 + 0819251000 | 163.22125776985513 | 569215 |

The [complete subset table](snowrecon_us_wa_north_follow.json) preserves failures and exact margins, mapped routes, the shared COG retry and host. Each promising subset has a separate mask within the same five-lot reservation. The missing cells preclude a 1 m verdict for all four.

## Utah · USFS R4 2023 only

The comparison met the 5 m tolerance on three non-overlapping 600 m squares. Both sources reference USFS R4. This establishes agreement between deliveries of that project only. The test does not validate other acquisitions, independent survey accuracy or a change to the shared gates.

| UGRC tile | USGS qualifying length (m) | UGRC qualifying length (m) | Absolute difference (m) | Longest steep run on both (m) |
|---|---:|---:|---:|---:|
| 1274_2040 | 326.43354954612926 | 323.43354954612926 | 3 | 11.485281374238571 |
| 1272_2053 | 283.52900397563417 | 283.52900397563417 | 0 | 9 |
| 1274_2036 | 62.48528137423857 | 62.48528137423857 | 0 | 0 |

USGS 1 m and UGRC 0.5 m bare-earth COGs were resampled bilinearly to the same 3 m grid. The shared descent algorithm selected each reference line on USGS terrain. Both grids were then sampled along those identical vertices. Length counts only downhill segments whose grade and both endpoint slopes are 15–25°. Full geometric length alone would be identical by construction. The shared D8 steep-run calculation used the same square mask on both grids. No new private site was measured in these terrain controls.

The [comparison evidence](snowrecon_us_ut_ugrc_gate.json) carries route coordinates, source tiles, archive SHA-256, grid hashes and three unusable reference windows. The Iron-area control lacked complete coverage. All usable controls were in the Wasatch area. The three pending sites from #328 (Iron and Weber) already have separate claims and cite different state projects. None of #353's three sites was pending. No Utah site was reclassified.

## Replay

Run `python scripts/snowrecon_wa_north_follow.py pierce subsets compare inventory` from the repository root with a fresh `.west/wanfollow` directory. The Pierce claim must already exist. The meter includes preliminary tile discovery and unsuccessful reads, so rerun byte counts may differ. The run used 73,934,923 metered bytes with a minimum of 5,872,259,072 bytes free. The 2 GiB transfer cap and 5 GiB disk guard remained in force.
