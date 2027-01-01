# Cache · steep terrain review

**Rule 10 remains unresolved.** The three lots share a recorded entity. Neither its name nor its full mailing tuple matched the excluded 16-014-0002 reference. That block remains **not a lead: resort or club land**. These three layouts have no candidate status.

## Operating land and control

Compared Cache County records against positive-area intersections with operating OpenSkiMap footprints and Weber County records for Powder Mountain and Snowbasin. Counts below distinguish fully comparable records from total intersections. The map can flag a conflict but cannot establish the operating boundary.

| Operating footprint | County | Complete / intersecting |
|---|---|---:|
| Beaver Mountain | Cache | 13 / 13 |
| Cherry Peak | Cache | 6 / 6 |
| Powder Mountain | Cache | 65 / 66 |
| Powder Mountain | Weber | 477 / 488 |
| Snowbasin | Weber | 6 / 17 |

Neither the entity nor the full mailing tuple matched any available comparison. Of 590 intersections, 23 lacked a complete comparison. Snowbasin had no Cache intersections. Keep the incomplete records and ultimate parent check open.

No match in the IRS Utah or Idaho exempt extracts (13,283 and 10,671 rows). Operating, development and parent name checks found no signal. Utah businessregistration.utah.gov previously returned HTTP 403. Ultimate control and private agreements remain unknown. No subdivision hit on the three lots. UGRC indicates buildings on all three while the county indicators are negative. Treat all as conflicting. Only 16-015-0005 flags high assessed value.

## Connected land

The [adjoining ledger](../../../data/nv90/review.json) contains 24 contacts. Of 11 distinct outside lots, eight have different recorded entities. The [comparison](../../../data/nv91/review.json) identifies three additional same-entity neighbours of 16-015-0005.

| Addition | Shared edge in metres | Other connection |
|---|---:|---|
| 16-015-0003 | 167.2332867579037 | |
| 16-015-0004 | 1452.4614770771063 | |
| 16-015-0008 | 789.7841091198251 | 424.5832548139724 m with 16-017-0002, point contact only with 16-017-0004 |

Each measured layout already reaches a mapped road at 0 m. The additions remain pending for gentler terrain, public clipping and native routing. No extra return or legal access is credited. Keep the 16-017-0004 single with 180.55712890625 m return and 2.0213442138228426 days in the [prior ledger](../../../data/ut88/review.json).

## Native 1 m review

Each row includes 16-017-0004. A is 16-015-0005 and B is 16-017-0002. Each retains 180.55712890625 m of 15–25° return. The mapped cat and return avoid sustained slopes over 35°. Upslope avalanche exposure remains 34,461 m² on each. These paths require field safety review.

| Addition | Vertical above floor (m) | Days | Over 35° (%) | Longest sustained (m) | Exposure (%) |
|---|---:|---:|---:|---:|---:|
| A | 262.46852229436854 | 3.0986394716291374 | 10.003730761520814 | 133.2426406871193 | 1.0661145059138868 |
| B | 259.85957984919105 | 3.01106314022321 | 15.156725374717391 | 248.6101730552665 | 2.137852097931381 |
| A and B | 262.46852229436854 | 4.090895358878852 | 10.239075717766687 | 248.6101730552665 | 0.9609239325019324 |

## Records and travel

Company or LLC indicator. On the combined footprint, Utah, NCED and PAD-US each show 0% mapped conservation easements. No mapped acquisitions, sales, forest exchange, Dingell or recreation hits. Two oil and gas hits and two estate hits need title review. Deed limits, actual swaps, legal winter access, maintenance and current sale status remain unknown. See the [unsent packet](manual.md).

| Addition | Airstrip km | Public km | Airline km | Major km | Town km | 50k km | 100k km |
|---|---:|---:|---:|---:|---:|---:|---:|
| A | 12.3 | 29.2 | 31.6 | 71.5 | 16.9 | 26.5 | 71.8 |
| B | 12.9 | 28.5 | 31.2 | 70.9 | 16.2 | 26.1 | 71.2 |
| A and B | 12.4 | 29.1 | 31.6 | 71.4 | 16.8 | 26.5 | 71.8 |

## v20.92 · Rule 10 remains unresolved

A single repeat of the county and operating-footprint comparison reproduced the same completeness counts. The earlier publication retained totals only, so individual failures cannot be linked across runs. The [retry ledger](../../../data/ut92/review.json) identifies the missing comparisons by footprint, county and position within this run. No incomplete record is treated as a negative match.

| Footprint | Outcome | Missing full mail | Also missing entity |
|---|---|---:|---:|
| Snowbasin | not_checked (webercountyutah.gov) | 11 | 1 |
| Powder Mountain | not_checked (webercountyutah.gov) | 11 | 1 |
| Powder Mountain | not_checked (gis.cachecounty.gov) | 1 | 0 |

No additional comparison completed. No available entity or full mailing match to the operating controls or 16-014-0002. The Cache and Weber UGRC LIR schemas offered no mailing field. The pinned operating map and refreshed Utah and Idaho IRS extracts supplied no substitute identity. Verify the 23 records, ultimate control and official operating limits manually. Keep all three layouts under steep terrain review and keep the earlier resort exclusion intact.

## 1 January 2027 · alternate reference check

**Rule 10 unresolved for all three layouts.** The UGRC Weber LIR geometry confirmed all 22 outstanding reference positions. The county parcel viewer found all 11 Snowbasin and 11 Powder Mountain parcels, but no complete additional comparisons were possible. Both groups remain not_checked (maps.webercountyutah.gov, 2027-01-01). One Powder Mountain record remains not_checked (services1.arcgis.com, 2027-01-01) because Cache LIR has no identity or mailing fields. The count stays at 567 complete out of 590. Confirm the remaining comparisons, official limits and ultimate control before reconsideration. [Manual list](manual.md)
