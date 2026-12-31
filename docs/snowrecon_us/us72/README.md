# Cache 669 and Idaho batch retries · 2026-12-31

[Eight alternatives](cache.json) · [Pair handoff](handoff.json) · [Retry log](retry.json) · [Valley parcel decisions](valley.json) · [Disk and transfer log](meter.json)

## Cache 669

The eight held layouts cover eight distinct parcels. Each is in the same recorded ranch-entity block in the county parcel service. State LIR verifies the lot keys, geometry and valuation fields. It has no comparable owner field. All identity and full mailing-unit comparisons stayed in memory. No registry request was made.

The earlier local IRS extract was unavailable. The public Utah extract returned a 7 December 2026 modification date. One exempt record shares the full unit. Its codes are 03, 1000, E12, 000000000 and 04, in the field order shown in the evidence. No exact match appeared among 5,676 normalized operating names. The match is non-club exempt under the stated rule. A common mailing unit alone does not establish control.

No checked county subdivision intersects the lots by area. LIR and the earlier plat check agree. FR40 zoning is insufficient to show a resort link. The county building fields do not confirm state improvement flags. Check structures before pursuing. None of the lots triggers the #445 total, building or per-hectare thresholds against the 13,279 usable observations in the pinned county class comparison.

**All eight remain unresolved.** No official permit polygon is available. The decision on accepting mapped distance alone remains open. Map separation can flag an exclusion but cannot independently clear a hold. The original tier, claims and scores remain unchanged.

Each layout has its own footprint fit, checked against #551. The linked native 1 m measurements preserve both routes and the exposure figures. The shortest qualifying same-owner option is 17-008-0002 + 17-008-0003. It returns 183.798828125 m and has 342.11889013891005 m above the floor, 10.82658682146269 days and 17,541 m² of above-return exposure. Travel was recomputed from that pair alone.

The pair has no mapped overlap in the three conservation layers. Federal and state exchange searches found no intersection. The limited patent snapshot cannot establish deed terms. A 14,684.043432695218 m mapped approach includes 3,816.87662383486 m aligned with county plowing and 46.96925998791326 m on a state priority route. The remaining 10,820.197548872446 m includes a 0.28064330417510064 m break. The crossing table retains the initial state-only overlay. County alignment refines the aggregate, using a 12 m tolerance and continuous matches of at least 50 m. Verify maintenance and gates, legal passage and recorded rights. Dated listing snapshots returned no match. Sale status remains unknown.

## Idaho

Only failed batch zero from each #551 inventory was retried. Each replay used the original edge geometry and host after a five-second backoff. Blaine timed out again and is closed for this round. Valley returned 675 records. Thirteen were public and two lacked usable keys or geometry. Of the other 660, 37 were excluded before terrain screening. These include 34 mapped triggers. Operating-name and ski-control matches also trigger exclusion. IRS matches require subsection 07 with an N-series code or an exact operating-name match. The 17 non-club matches carry a review flag only. Sixteen have prior citations and one needs boundary review.

After exclusions, 411 prior records were cited, 123 required boundary review and nine were over 5 m from the edge. Of 80 remaining records, one lacked a qualifying floor and 79 missed the relief threshold. Maximum relief above the local floor was 32.44140625 m, a shortfall of 117.55859375 m. No parcel reached block selection or new lidar acquisition. Decisions cover this batch only.

## Checks

Run `python -m pytest -q tests/test_us72.py` and `node tests/us72_browser.cjs` for offline evidence and Plot Swipe checks. The acquisition script uses a dedicated SNOW_NEIGHBOUR_WORK directory, #551 inputs and the existing local geospatial caches. Live acquisition is separate from tests. Do not replay the completed county retries this round. The disk log records free bytes from df. The transfer meter reserves requests against the 2 GiB cap.
