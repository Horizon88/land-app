# Montana extensions, missing grids and Kenai controls · 2027-01-02

No new verified lead. The two western Montana layouts share one return. Both are floor-sensitive with no route floor. Steep exposure and affiliation checks remain open. The PR links to the commit-pinned Plot Swipe card. No plot was newly picked or submitted for a peak photo.

## Four extensions from #757

The five-station originals keep their original status. Of 1,075 originals, 118 reached the extension search and only the two Sweet Grass layouts retain a floor. [Finds](finds.json) gives full IDs, seven straight-line travel distances in km, own-footprint fits and measurements. The Montana abbreviations below are the two digits after 180496.

| Layout | Floor m | Return m | Vertical m | Days | Road m | Above 35° | Longest m |
|---|---:|---:|---:|---:|---:|---:|---:|
| 20 + 21 + 28 | 2195.800 | 150.233 | unknown | unknown | 814.057 | 1.235% | 132 |
| 20 + 28 + 29 | 2195.800 | 150.233 | unknown | unknown | 814.057 | 1.049% | 132 |
| Sweet Grass first + north + west, archived | 2236.421 | 482.559 | 804.405 | 7.797 | 749.448 | 11.132% | 212.823 |
| Sweet Grass first + north, archived | 2236.421 | 482.559 | 804.405 | 4.742 | 749.448 | 14.427% | 212.823 |

* Native 1 m identity checks found zero differing cells and zero missing required cells. Both layouts use the same 423.443292 m line entirely on lot 28. Lots 20, 21 and 29 carry 0 m. The route has five stations, with the sixth 60.857027 km away. The measured 150.232666 m drop and 814.057445 m road distance remain geometric observations. Start clearance is unknown. No discretion.
* **Sensitivity only.** Adding lot 20 shifts the pair centers by 685.825860 and 690.958600 m. The sixth station moves from 60.412495 to 59.727358 km and from 60.397561 to 59.748960 km. Only the combined footprints give six stations, r² 0.724247 and 2195.799866 m. The hypothetical stops, vertical and days are isolated under sensitivity in the ledger.
* The cat route and descent avoid sustained steep ground. The 1 m flow test finds 10,694 m² of overhead exposure reaching the return, up to 39.94° with 145.41 m of drop. Steepness remains a warning.
* [Leave-one-out checks](roles.json) hold the floor fixed solely to isolate each lot's contribution. The descent runs on 28. Adding 20 contributes 2.650623 days in either layout. This is a capacity sensitivity only. Both original pairs still have only five stations.
* [Diligence](dd.json) draws on the corners104 same-owner graph, class and per-lot resort, subdivision, improvement and value screens. No positive flags. Parent or mailing affiliation remains unresolved. The four lots have 11, 7, 9 and 10 recorded neighbors respectively in order 20, 21, 28, 29. All recorded public overlaps fit within both 5 m limits. The class is ranch entity. PAD-US 4 mapped easement area is zero. Deed restrictions and exchanges are unknown. The nearest mapped winter service lines are 1,876.90–4,060.21 m away. Plowed access is unknown. The January 2 local listing check found no exact or nearby match within 250 m. Sale status remains unknown.
* Sweet Grass uses the existing sweetgrass and sweetgrass-rule7 records unchanged. Resort affiliation remains unresolved. No decision requested.

## Seven Montana retries

[Native evidence](ranks.json) includes product URLs, valid counts, station fits, contacts by reference, identity tests and stop diagnostics. The TNM catalog recovered after transient 504s. The first two catalogs matched #738, so its validity checks were reused. The other five retained footprints use the #668 width and depth rule. No ranking beyond 645 was opened.

| Rank | Products | Valid cells | Longest return m | Start minus floor m | Result |
|---|---:|---:|---:|---:|---|
| 538 | 0 | 0 | — | — | no_valid_product, n=5 |
| 540 | 2 | 0 | — | — | no_valid_product, n=5 |
| 559 | 3 | 105948 | 7.437012 | +224.604093 | measured, short return |
| 578 | 2 | 160056 | 7.287109 | +148.198912 | measured, short return |
| 597 | 3 | 418068 | 8.472168 | +27.952652 | measured, short return |
| 603 | 1 | 302940 | 30.613281 | −8.771457 | measured, short return and below floor |
| 626 | 3 | 85140 | 1.008057 | +319.189957 | measured, short return |

No qualifying endpoint. No discretion, including on 603.

## Kenai · laz_463_pilot

Only two of the 1,281 gate76d fits also met the 150 m relief screen in mask70's 10 m proxies. Each has ten stations, r² 0.549643 and a 349.922593 m floor. Borough class confirmed private. In-memory comparison found two adjoining nonprivate lots per window and no same-owner extension. Each window uses the LPC tile with greatest catalog overlap. The combined TNM envelope returned zero native 1 m products, consistent with #742. No proxy was used as a control.

| Window | Proxy relief m | AK_Kenai_2008 tile | LAZ payload | Ground support | Independent / aligned pairs | Outcome |
|---|---:|---|---:|---|---|---|
| 03524006 | 292.369873 | 002614 | 4,501,446 B | 5/14 centers, 2,835/6,174 grid cells | 0 / 0 | failed, tile deleted |
| 03524009 | 235.515015 | 002603 | 0 B | unknown | unavailable | repeated HTTP 429 after backoff, stopped, empty file removed |

[Tile record](kenai.json) includes the actual centers and counts. PDAL read 1,051,218 points on the first tile. The cropped sample retained 1,084 unique class 2 ground points. Horizontal reprojection to EPSG:3338 preserved US survey foot heights, converted by 1200/3937. Fourteen evenly spaced indices on the interior 3 m lattice supplied 21 × 21 grids at 1 m spacing. The original #463 IDW uses returns within 1 m and no extrapolation. All 14 centers must be supported and independent and aligned errors must stay within 0.5 m. Maximum error is unknown. Neither window supplied a usable surface. No solver, stop, pass or terrain rejection. Pilot closed for this round.

## Reproduction and limits

Run scripts/snowrecon_pilot120.py from the root to render offline, then node scripts/dossier_targets.mjs. Acquisition is separate. In a fresh marked scratch run use part0, first, roles, finish0, ranks, finish_mt, kenai, inventory, control_inventory, pilot, then stage("end"). The gate fails closed on missing controls. No additional requests to the rate-limited service this run.

The [meter](disk.jsonl) records 87,404,506 MT bytes and 4,537,753 AK bytes including metadata and probes. Scratch cleanup removed 402,894,848 allocated bytes. No shared tiles were removed. The repository-wide dossier check still stops on the pre-existing Japan page docs/snowrecon_b71_r16.html at tests/snowrecon_dossiers.mjs line 123. The scoped browser check follows the viewer link at 390 and 1280 px.
