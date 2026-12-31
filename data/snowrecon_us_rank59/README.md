# Idaho, Washington, Oregon and Nevada · 31 December 2026

Evidence for 15 frozen ranks and five earlier cards. Historical 15–25° returns are vertical drops. No score, tier, claim or resort-screen changes.

## Adams County · terrain only

Rank 157's original triple includes RP17N02E102400 with 30.42632105305016 m BLM SMA overlap depth. Its exact prior claim is cited in sites.json. Removing that lot and adding RP17N02E030800 produced four terrain comparisons clearing the numerical gates. All have a mapped road gap of 0 m and return of 170.1595458984375 m. The shortest lot list comes first.

| Lots in addition to RP17N02E030800 + RP17N02E040001 | Days |
|---|---:|
| None | 3.0761443313877455 |
| RP17N02E090001 | 5.91919365972657 |
| RP18N02E320001 | 3.1725649332674006 |
| RP18N02E330001 | 3.0761443313877455 |

**No lead pending resort and title review.** The county mailing field indicates one company block. Recorded ownership and development affiliation are unverified. The five lots intersect no mapped Idaho winter-sports or resort polygons or piste members in the cached OSM extract. No direct mailing-name or complete address match appeared among 17 county controls selected by the two local resort terms and ski-resort text. The shared care-of field could not distinguish controls. This comparison cannot exclude parent companies. No positive improvement, subdivision or high assessed-value flag appeared (three times the local median per acre). The expanded adjacency ledger covers 19 IDs. Deed and land-exchange limits, easements, winter road rights and sale status remain unknown. The 0 m road gap says nothing about winter access.

## Follow-ups to #491

- Cowlitz (100) remains ownership_unverified. Three attempts with backoff at each host gave connection failures at gis.co.cowlitz.wa.us and timeouts at gis.cowlitzwa.gov. Retain the state parcel comparison at 133.98779296875 m.
- Of 34 boundary holds, dropping one lot leaves a connected remainder within 5 m on every map in 25 cases (4/6 at 95, 2/2 at 103, 1/8 at 109 and 18/18 at 124). These are map checks only. See each site's boundary.layouts for every removal and boundary.depths for areas and depths by lot and source. Only RP37N06E210001 was a new connected, clear remainder.
- At 109 the two large depths are from **Idaho state ownership**. The 1 m mosaic hash matches #491. The eligible single returns 72.84033203125 m. The original pair trimmed across all public layers loses 22383.922997785598 m² and returns 91.01416015625 m with 334.3418183368062 m above floor and 5.743982161067262 days. This comparison requires a survey or lot-line adjustment and cannot receive a claim.

| Rank 109 lot | PAD-US depth m | BLM SMA depth m | Idaho depth m |
|---|---:|---:|---:|
| RP37N06E210001 | 0.0032834767540429926 | 0.6910601790113705 | 0 |
| RP37N06E281200 | 0.00307965158659892 | 0.6965978732042024 | 6.78279232361021 |
| RP37N06E290001 | 0.0014438438127607586 | 1.0392728208557922 | 14.533156877742124 |
| RP37N06E300001 | 0.0018931624354809676 | 0 | 14.56207746527326 |

### Valley · OBW-ID-3D3158159C7AE055 (124)

| State ID | State area m² | IDL intersection m² | Largest county intersection by ID |
|---|---:|---:|---|
| RP13N05E080005 | 2580548.1973527297 | 0 | RP13N05E080006 |
| RP13N05E170005 | 2593299.0649756733 | 0 | RP13N05E170006 |

Neither state identifier survives in the county sample. No duplicate county IDs. IDL maps state ownership and cannot establish private succession. The reconciliation table in sites.json includes every positive intersection. As a comparison, take county lots with most of their own area inside an old lot and in the same block as its largest intersection. The five-lot footprint adds 38321.64126044218 m² and removes 84214.8461912383 m². Two groups are separated by at least 21.235613460309725 m. Of nine connected layouts, three require boundary review and six measured at most 82.3641357421875 m. These are possible splits only. Identity needs documentary verification.

## Frozen ranks 131–170

All 15 centroids were fitted before their mosaics. R0 requires six SNTL stations with GHCN USS records within 60 km and r² ≥ 0.4. Eleven had fewer than six. Washington ranks 138 and 146 had 10 and 20 with r² of 0.10853113899930167 and 0.37277405310711614. Elko had five and r² of 0.30333091252344213. No borrowed floor. All Bonner sites stayed blocked before measurement. Rank 136 shares 819.1735950230457 m with 070001A in a different block and touches 080002A at a corner only in the same block. See cross.json and handoff.json for all links.

Rank 157 had 97 layouts (80 boundary holds, five reserves, 12 measured). Rank 163 had 147 (138 holds, three reserves, six measured with maximum return 82.8424072265625 m). The latter uses statewide geometry with matching Valley County block checks. Each eligible layout excludes mapped public strips. Four- and five-lot alternatives remain reserves. The three public layers are tested separately per lot. The ledger contains local block numbers and classes only. Adjacency is evaluated within each query. Travel distances accompany each layout.

## Verification

Run `node tests/rank59_replay.cjs --check`, `python scripts/snowrecon_rank59.py check`, `python -m pytest -q tests/test_rank59.py` and `node tests/rank59_browser.cjs`. The ranking is frozen at b9b95575. A live replay requires an empty INLAND_WORK, the #484 caches and Git object 0976fbab33e1aec585330f64183daf5d723eacb1 for the previous evidence. Run `python scripts/snowrecon_rank59.py replay`. Reassess any changed controls before publication.

See sources.json for disk samples and transfer logs. Largest run 223481006 bytes against 2147483648. Disk started at 49 GiB free and had 47 GiB free before cleanup. Shared tiles retained.
