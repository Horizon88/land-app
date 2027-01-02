# Weber extensions and Uintas coverage · v21.22

**No new verified lead or discretion case.** [Part 0](prior.json) records 58 layouts and 15 complete native measurements from #780. The longest return was 118.660400390625 m. None qualified.

## Same-owner rings first

The [contact table](rings.json) preserves every #768 comparison and exact gap, edge and overlap. The counts below use the outer lot's ring. The original anchor contacts were checked too. Existing measurements are read from the pinned [native ledger](../ut120/weber-results.json).

| Pair | Outer contacts | Retained edge (m) | Anchor return (m) | Pair return (m) | Shortfall (m) | Start minus floor (m) |
|---|---:|---:|---:|---:|---:|---:|
| B04 | 20 | 806.6199851276677 | 135.5263671875 | 135.5263671875 | 14.4736328125 | −193.43314281124594 |
| B05 | 8 | 207.83055559532474 | 101.973388671875 | 101.973388671875 | 48.026611328125 | +90.7548660083362 |

B04 has 14 different records, four partial matches, one other land class and the original anchor. B05 has six different records, the original anchor and lot 170910058. That last lot has 0 m of shared edge and 0.0201066141330557 m² overlap. Neither ring has an untried verified positive-edge addition. Both are marked `no_untried_neighbour`. There was no connected B05 addition to screen for 40 m of extra relief. No new floor or lidar measurement was assigned. The Weber triple is unchanged.

## Uintas

Each [TNM lookup](catalog.json) used the retained polygon envelope with a 65 m margin. All six previously empty checks were attempted once. No new layout was measurable.

| Layout | Direct response | Result |
|---|---|---|
| U01-1, U01-2, U01-4, U04-1 | HTTP 200 | Zero 1 m products |
| U01-3, U05-1 | HTTP 504 | Direct result unknown. Both bounds lie inside U01-4's empty search. |
| U10-1 | HTTP 200 | Three catalog products, four distinct grids including the prior index. Incomplete. |

[U10 cell audit](coverage.json) used original 1 m cells inside the required five-metre buffer. Both western products have easting 592096.62010443 m, outside the 0.001 m grid tolerance. No resampling was used. The eastern FEMA product contributed 579,761 cells. All 62,040 valid eastern WestEast cells were already covered. Of 1,360,825 required cells, 781,064 remain missing. Missing data makes no terrain claim. U09 stays closed at 148.439453125 m because its start is 288.80255791643276 m below the floor.

## Extension guard

The [read-only controls](controls.json) use the corrected #765 records and the archived Sweet Grass geometry. Lot 20 carries 0 m of the 180496 return. Removing it leaves road reach and 3.417159437465631 or 3.1433090007524584 days. Its role is `centroid_only`. Both route pairs have five stations and no floor.

Sweet Grass west carries 137.02503767956853 m of the separate mapped descent with 179.22802734375 m drop. This route qualifies west independently of the capacity increase from 4.742419609834572 to 7.797399069314837 days. The trio remains together under steep review at 2236.420707153126 m floor, 482.558837890625 m return and 804.4054647218741 m vertical. Sweet Grass and Adams resort control remain unresolved. No new plot was picked or reported to Edmund.

## Verification

Use the ut121 environment with data/ut122 appended to PYTHONPATH. For a fresh run use an empty output directory, run run122, the s2p90 calibration, guard122 and validate122, then m.cleanup('end') and report122. The [meter](disk.json) records 4,175,168 bytes. Each sparse tile was removed before opening the next. Shared tiles were retained.

The 11 viewer outlines reuse the corresponding ut120 records. Regenerating targets.json preserves every shortcut. Offline checks use pytest on data/ut122 and node tests/ut122_browser.cjs. S2 and S2-P calibration and all 70 hashes match. M1 on, M1b and #411 off. No module, workflow, Japan or frozen-package changes. The existing repo-wide Japan stop at docs/snowrecon_b71_r16.html is outside scope.
