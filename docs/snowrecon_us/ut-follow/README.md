# Utah boundary and ownership follow-up · 31 December 2026

Eight existing cards carry the new evidence. No new lead, tier, claim or score. The empty handoff means no qualifying addition to Weber rank 14 and no eligible whole-lot Rich alternative. Getting-there distances belong to the existing card centroid. Road reach does not establish legal or plowed access.

## The blank Weber key

The #496 frontier belongs to rank 57. The 2.841977749177906-day block in the brief belongs to rank 14. Block ordinals are local. Replaying the frontier before deduplicating IDs revealed two geometries with empty strings. The following numbers identify source features only.

| UGRC object | Area in EPSG:5070 (m²) | Exact LIR object | County assessor object covering interior |
|---|---:|---|---|
| 94234 | 85209.19518429466 | 127020 | 94483 |
| 94262 | 1816.1706732700522 | 127027 | 94484 |

The LIR parcel fields are blank. The assessor's 2026 polygons covering the interior have a zero placeholder. No usable secondary key exists. The ledger preserves the smaller intersections with neighbouring polygons. None justifies assigning a neighbour's ID. Both IDs and block memberships remain null. No new route was measured. Rank 14 block 1 retains its 398.128662109375 m return at 2171.818154525809 m and falls 0.1580222508220941 days short. No capacity discretion applies. Earlier Rule 10 exclusions stand.

## Rich and Iron

Each lot is checked independently against PAD-US 4.0 fee, BLM SMA and Utah Trust Lands land ownership in EPSG:5070. Each overlap must touch the boundary and be at most 5 m deep. Public and tribal parcels remain excluded. The ledgers include depth, area and bounding box by source. The trimmed comparison subtracts the union once.

Rich has one private neighbour and five public neighbours. The county search failed TLS validation and the statewide LIR schema lacks an ownership field. Identity is pending. Screening all seven regardless of identity leaves zero eligible lots. The parent exceeds 5 m on every source. The private neighbour also exceeds 5 m on every source. The parent loses 4483.101061233552 m² after trimming. On the #487 floor of 2167.7427931577504 m the remaining 1660787.8878124068 m² gives 193.49792949849962 m vertical, 4.774078995146848 days and 146.356689453125 m return, short by 3.643310546875 m. This survey comparison uses USGS 1 m windows because #496 reported only a boundary check.

All 17 Iron lots have zero overlap on all three sources. Each of the 46 exact lot sets refers back to #496. No ownership retries, substitutions or reused measurements for other lot sets.

## R0 and Weber 151

Ranks 132, 142, 156 and 169 have 13, 11, 11 and 9 stations respectively. All four fits fall below R² 0.4. Only rank 151 qualifies with 20 stations and a 2180.0187981481513 m floor.

The county comparison used 77 complete references from the #481 searches. The same recorded name and full mailing field link the three measured lots. Neither field matched the reference set. The OpenSkiMap check uses the three extracts pinned by UsaD at 7d12026f. It uses operating polygons plus 25 m buffers in UTM 12N for operating runs and lifts without a linked polygon or linked to point areas. These data cannot establish corporate independence or legal boundaries.

| Lots | Vertical above floor (m) | Return (m) | Days |
|---|---:|---:|---:|
| 230110005 | 221.7326666955987 | 166.82421875 | 6.045492900890252 |
| + 230110010 | 284.0087897424737 | 166.82421875 | 7.755102958569017 |
| + 230110030 | 285.7963873987237 | 166.82275390625 | 7.712726035895615 |

Each option retains both clear routes. The small return difference on the expanded mosaic is below practical precision. Neither forest layer supplies a high point within 5 m. Each lot has a reported house. The first two exceed the $1 million market-value flag. The assessor's market figures are not asking prices. Verify control, subdivision status, structures, deeds, easements, legal access, plowing and sale availability before treating any option as a lead.

## Replay

Run `node scripts/snowrecon_ut_follow.cjs` against the frozen b9b95575 snapshot. For a fresh acquisition set `SNOW_NEIGHBOUR_WORK` to a new directory and run `python scripts/snowrecon_ut_follow.py collect` then `python scripts/snowrecon_ut_follow.py publish` with the SnowRecon environment and pinned map cache. The run uses a 2 GiB meter and 5 GiB disk guard. The route calculation uses a 3 m working grid from USGS 1 m products, with native coverage and above-return exposure checks. The scoped tests run offline.
