# Kootenai floor review and 17 frozen ranks

31 December 2026. Evidence only. No new lead, tier, claim or score change. The 15–25° return is the historical comparison. It does not recalculate live CR-B scores.

## Kootenai · floor_provenance_review

The published 1319.7895291099082 m exactly reproduces the #221 seed IDS-48N01E215000-48N01E217800 in id-sweep/index.json, reused in #240 by snowrecon_mtidwy_assemblies.py for mtidwy-assemblies/index.json. Its six Idaho SNTL stations were 535, 594, 600, 623, 752 and 803 (r² 0.9482581931856949). Station 752 moves from 59.934609135254995 km at the seed to 60.33940635393053 km at the four-lot centroid. That leaves five stations (r² 0.9037426925436824), hence no_R0_floor (n=5). The #484 return of 148.89697265625 m is 1.10302734375 m short of 150 m. Discretion holds only on the seed floor. No new raster was needed.

## Floor before terrain

The 60 km fit uses SNTL stations with their own GHCN USS records, at least six stations and r² ≥ 0.4. The local station catalogue dates to 26 December, GHCN inventory to 29 December and daily cache through 30 December 2026. See sites.json for both centres, station IDs and exact fits. All 17 centroids were checked before acquisition.

Ranks 91, 104, 106, 107, 110, 115, 116, 117 and 126 had fewer than six stations. Ranks 114 and 130 had 12 and 7 but r² was 0.2663544356848172 and 0.302481453555854 respectively. None received a mosaic. No Bonner site qualified. Resort clearance remains unresolved and the acquisition guard blocks those lots.

| Rank | Stations | Measured | Boundary review | Reserve | Maximum return in metres |
|---|---:|---:|---:|---:|---:|
| 95 | 9 | 7 | 6 | 0 | 89.1474609375 |
| 100 | 9 | 1 | 0 | 0 | 133.98779296875 |
| 103 | 8 | 2 | 2 | 0 | 81.5064697265625 |
| 105 | 10 | 32 | 0 | 31 | 107.640380859375 |
| 109 | 6 | 0 | 8 | 0 | withheld |
| 124 | 9 | 15 | 18 | 14 | 102.271240234375 |

Of 136 layouts, 57 have measurements (three exact #484 sets at 105), 34 require boundary review and 45 are four- or five-lot reserves. Each site records previous gaps, contacts, local block numbers and classes, forest corners, overlap depths and travel distances. Block numbers apply only within each query. Overlaps up to 5 m deep are clipped. The two parent lots at 109 have depths of 6.78279232361021 and 14.533156877742124 m. Rank 124 remains on parcel identity review. Neither state ID matched Valley County and the largest county intersections cover 91.20347305052606% and 85.71319673078942% of the respective state lots.

Rank 100 neighbour ownership is pending_retry (gis.co.cowlitz.wa.us, gis.cowlitzwa.gov). The comparison covers only the Washington state parcel. After the SMA envelope error, the public USFS feature 465 was retrieved individually. Four USGS native tiles passed pixel identity. No point-cloud fallback was used. Idaho uses windowed USGS 1 m data. No promotion is implied while title, winter access, sale, resort and building checks remain unresolved.

## Bonner handoff

cross.json covers 28 pairs among eight lots. All three linked local pairs still have only five stations together. Rank 126 shares a recorded block and 1622.8989559430506 m edge with RP59N02W080002A. It overlaps RP59N02W040001A on a different block by 2.2331259606089255 m² at 0.002869194345632496 m depth. These use Bonner Cadastral_Public layer 0 at precision 9 in UTM 11N. The separate #487 EPSG:5070 figures are retained alongside them. Reserve links were referred to UsaC without measuring those sites. handoff.json also gives UsaD 113 layouts with additions.

## Replay and budget

Run `node tests/floor57_replay.cjs --check` for the b9b95575 ranking, `python scripts/snowrecon_floor57.py check` for card text, `python -m pytest -q tests/test_floor57.py` for evidence and privacy, and `node tests/floor57_browser.cjs` for all cards at 390 and 1280 px.

For a fresh acquisition set FLOOR57_WORK to an empty directory and run `python scripts/snowrecon_floor57.py replay` with the #484 snow, road and travel caches. Live sources may change. The historical county connection failures are recorded in sources.json. That file includes request and disk logs, window reservations and tile proofs. The largest run used 724099186 bytes against 2147483648. Free disk was 46 GiB at close, above the 5 GiB guard. Shared tiles were retained.
