# Gallatin W2 · 31 December 2026

**Keep 06025623101010000 alone.** The [Montana DNRC cadastral](https://gis.dnrc.mt.gov/arcgis/rest/services/DNRALL/Cadastral/FeatureServer/0) returned all eight adjoining parcels in [the earlier ledger](../../../data/snowrecon_us_due_diligence/W2-MT-06025623101010000.neighbours.json). All four edge neighbours have different recorded ownership. Neither same-owner corner can be reached by an edge-connected chain of any size. The existing outcome, tier and score stand.

[Contact measurements and crossing coordinates](audit.json) · [Unsent road and records packet](../top5-pair/gallatin.md) · [Travel, title, sale and winter sources](../top5-dd/W2-MT-06025623101010000.json)

| Adjoining parcel | Recorded match | Shared edge m | Distance to mapped road m |
|---|---|---:|---:|
| 06025613101010000 | Same | 0 | 0 |
| 06025614101010000 | Different | 1613.7831040689548 | 335.5591105970329 |
| 06025615101010000 | Different | 0 | 1915.417768093684 |
| 06025622101010000 | Different | 1606.6642148901587 | 1907.8100632002643 |
| 06025624201010000 | Different | 1605.4121977592783 | 0 |
| 06025625101010000 | Same | 0 | 1058.6235352472177 |
| 06025626101010000 | Different | 1613.005016534335 | 1473.5568217998461 |
| 06025627101010000 | Different | 0 | 2387.958583960469 |

The shortest straight connection to the mapped approach crosses 06025624201010000 for its full 294.1335677184581 m in UTM zone 12N. The existing road inventory reports 294.13326781273156 m. The independent nearest TIGER road measurement is 294.13356771847344 m. None proves a right of way or reliable winter travel. The Gallatin draft asks for the recorded alignment, any grant, permitted uses and winter limits.

The [two existing blocks](../../../data/snowrecon_us_neighbour_evidence/scope.json) containing 06025613101010000 add 49025807301010000 and optionally 49025818301010000. Both measure 175.72119140625 m return. None of the 43 related multi-lot [layout records](../../../data/snowrecon_us_neighbour_evidence/layouts.json) contains W2. The audit preserves each floor and measurement status, including pending results. No new layout qualified for lidar or a ranking substitution.

## Existing parent evidence

- USGS 1 m sources on the #406 3 m analysis grid give 391.647216796875 m above the floor, 155.86669921875 m return and 4.677848614367594 days. Cat and descent clear. [Exposure](../../../data/snowrecon_us_exposure/measurements.json) records 0% sustained steep share, a longest run of 34.242640687119284 m and 17,606 m² of potential upslope exposure (0.679472152872358%). This is a terrain warning, not a forecast.
- No adjoining cadastral polygon overlaps the parent. The [original terrain masks](../../../data/snowrecon_us_owner_blocks.json) record PAD and state strip depths of 0.3551831636735172 m and 0.005557785325181629 m. The independent PAD-US 4.0 USFS fee overlay reaches 1.2456304583692863 m into W2, 1.5286359442706825 m into the road-touching corner and 2.2253719361853284 m into the other same-owner corner. All three stay within 5 m. The separate fee layer does not replace the lidar masks.
- The [ranking replay](../top5-pair/top5.json) retains W2 at fifth, fourth in the Deschutes pair scenario. There is no Gallatin addition to rescore.

## Reproduction

Run `python scripts/snowrecon_gallatin_w2.py` with the shared TIGER roads and Montana PAD archive available. The query compares normalized records in memory and retains equality only. Run `node scripts/snowrecon_top5_rank.cjs --pair --check` for the pinned ranking and `node tests/top5_dd_browser.cjs` for the cards. Free disk was 6.2 GiB at start and 6.0 GiB after tests. DNRC responses totalled 8,194 bytes under the 2 GiB cap. Shared tiles were untouched.
