# Revised snow floors · 1 January 2027

[Phone cards](index.html) · [Before and after](compare.json) · [Counts, review queue and disk](summary.json) · [Gap ledger](gaps.json)

**Four unpublished King County alternatives fall below 150 m of supported vertical.** The only published pair among the 123 comparisons still needs steep terrain review. No published or reportable loss needs supervisor attention. No new candidate or M1 case entered the queue. This comparison leaves published decisions, scoring, claims and tiers untouched.

| Audit state | Revised floors | Unchanged | Lost eligibility | New candidate | New floor near miss | Lost R0 | New M1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| ID | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| OR | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| WA | 123 | 119 | 4 | 0 | 0 | 0 | 0 |
| WY | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## What changed

The [pinned audit](https://github.com/Horizon88/land-app/blob/8b5eae4feccb5676c208076ea9bf92a5b7fe8e91/docs/snowrecon_us/audit82/audit.json) flagged 1,595 records nationally. The four-state subset uses 15 distinct Washington parcel geometries. The [earlier Snoqualmie west fit](../wa-west/fits.json) gave 1023.7720276818787 m at 17 stations, r² 0.44206225385916764. All 123 unions reproduced their audited floor, n and r². Each comparison includes both station lists.

| Footprint floor (m) | n | r² | Layouts |
|---:|---:|---:|---:|
| 1073.4118419968393 | 21 | 0.5245480133563118 | 16 |
| 1073.4895481726664 | 20 | 0.5156489483986041 | 11 |
| 1081.9979621181787 | 19 | 0.5193581683972035 | 96 |

- The four losses share 0321099001, 1021099002 and 3422099001. With and without 3322099001, vertical falls from 154.49628286499626 to 96.27034842869625 m. Adding 0421099001 to either changes vertical from 156.24957876343376 to 98.02364432713375 m. All four retain a 163.85845947265625 m return. The comparison calls this transition from steep terrain review to failure `pass_to_fail`.
- Published 0221109001 + 0321109001 retains 183.4461669921875 m of return. Vertical falls from 478.49005727905876 to 428.85024296409824 m. All 20 remaining steep reviews still need field assessment. The other 99 layouts remain failures.

Replayed the [archived gates](../../../data/snowrecon_us_block_meagher/retries.json) before applying the floor difference to supported vertical, bounded by zero and relief. Only the parcel union determines the revised floor. The comparison holds the original route, above-floor ski acreage and capacity model output fixed. Those quantities would need fresh measurement before promotion. Both clear routes are required to retain steep review. No comparison confers land eligibility.

## Evidence gaps · partial coverage

[Washington contacts](adjacency.json) cover 144 parcels, 1,320 directed contacts within 5 m and 443 newly documented layout ledgers. Twelve contacts lack usable lot keys. Only positive shared edges connect parcels. [King County](county.json) returned 73 records. Complete normalized tax-contact information was comparable on 64. All 123 comparisons have a matching tax-contact edge chain and at least one high-value flag. This does not verify ownership, so same-owner high corners remain open. Verify recorded ownership and operating affiliations, title and easements, winter maintenance and sale status before relying on a layout.

The [native grid checks](summary.json) still lack 2,473,865 of 4,032,834 required 1 m cells in Lewis and 10,067,060 of 10,067,060 in Pierce, including the 5 m buffer. No substitution or interpolation. WA DNR previously returned HTTP 403. A complete native product or two independent controls for an alternative are required.

[Idaho county checks](idaho.json) cover both Boundary sites and the Bonner rank 113 trio. In Bonner the first two share a record and 403.6876027731551 m of edge. The third shares 397.8429820244569 m with the first but lacks a matching record. Do not treat the trio as a verified same-owner layout. The ledger cross-references three prior Idaho contact gaps, 19 own fits and two exact lidar and exposure records in [ID74](../id74/sites.json) and earlier ledgers. Both lidar records remain floor near misses. Open cells remain listed individually.

## Scope and controls

- Carbon WY belongs to UsaA (#603). Other OR and WY gaps remain with their assigned lane. [Shoshone and Benewah](../discretion-id/index.html) remain final under #592. Adams 157 and Bonner 2 are reserved for Edmund.
- Ranks 384 and 459 and Wallowa 204905-6400 remain held for operating terrain. See the [Wallowa evidence](../../../data/snowrecon_us_ranges79/README.md). Idaho County [RP38N14E270010A](../discretion-id/RP38N14E270010A.md) stays in operating land review under corrected #604. The timber parcel match involved runs only.
- Keep the Cache, Weber 57, Powder Mountain, Madison and Yellowstone Club controls separate and last. [Calibration](calibration.json) reproduces the Sweet Grass trio, including a return ending below its snow floor. The original audit assigns some out-of-state records to WA, including a Sweet Grass pair. The gap ledger preserves its labels and defers that pair. No revised-floor record has this ambiguity.

## Reproduction

Use an empty external scratch directory with control and jobs subdirectories. Set SNOW_NEIGHBOUR_WORK to control for the controls command, then jobs. Run scripts/snowrecon_floor86.py separately with parcels, rings, county, index, native, idaho, replay, gaps and publish in that order. The metered inputs include county requests, USGS windows and the control replay. Existing tiles are read only. Only aggregate tax-contact comparisons and public parcel identifiers are retained.
