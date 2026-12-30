# Idaho and Wyoming forest edges

[Open the four cards in Plot Swipe](../../index.html#snowrecon-fs-edge). No new site passed. Two cards qualify for discretion, one is short on capacity and one needs more lidar coverage. The diligence handoff is empty.

| State | R0 cells | Cells returning parcels | Parcel records | High corners | Resolved blocks | Layouts | 10 m passes | Final passes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Idaho | 54 | 22 | 3,384 | 32 | 21 | 1,541 | 920 | 0 |
| Wyoming | 63 | 52 | 4,563 | 437 | 401 | 521 | 1 | 0 |

Counts include repeat appearances across cells with different snow fits. Idaho returned records from seven counties. A zero from the statewide service cannot establish the absence of private land. Eight Wyoming high-corner records had nonunique county/parcel keys and remain unresolved. Eleven blocks extended across cell edges. The search followed them beyond the boundary and records their outside acreage. No block was cut at the cell edge.

## Selection and evidence

The search starts from the PAD-US 4.0 fee polygons managed by USFS in each state. The dissolve precedes clipping to each R0 cell, so cell borders do not create frontage. The search uses EPSG 5070 for land comparisons. It checks a 50 m boundary buffer with count and object-ID parity per batch and verifies the size of each geometry page. Idaho cell 151 required an explicit buffered polygon after the service rejected a multipart line. Cells 3 and 4 in Idaho use the updated fits from the manual AWDB impact table. No R2 decisions enter this deck.

Public and tribal exclusions precede the elevation screen. Private classification is a screening inference from the available public flag, a usable comparison value, exclusion of government and tribal labels, and PAD-US. Wyoming provides no separate private flag. A matching record does not verify title. Names are compared only in memory. The published ledgers retain parcel identifiers, component relationships and measured figures. Non-parcel labels are withheld. Null maximum elevations indicate an exclusion before terrain measurement or no cell centre inside the private footprint. The strip diagnostic uses the Montana builder's maximum inward depth. The search removes the entire intersection even for an accepted strip of at most 5 m.

The search requires positive perimeter contact within 10 m and a maximum at least 150 m above the R0 floor. It follows every connected same-owner ring at all elevations, without an acreage cap. It enumerates one to three lots first and expands up to five where needed. It checks the road, above-floor vertical and return before running the more expensive route and capacity checks. A failed early gate retains its value and margin. The road distance is to TIGER 2025 S1100, S1200 or S1400 geometry. This establishes neither winter access nor legal access.

The initial surface is USGS 3DEP 1/3 arc-second data resampled onto a 10 m local UTM grid for routing. Every 10 m pass was checked against the TNM index and 1 m COG windows on the shared 3 m analysis grid. Windows can be shared across layouts. Each result uses the individual private footprint and its own floor. The 846 Idaho lidar failures include variants. Another 74 layouts in Boise County lacked a complete surface even after a footprint-specific retry. They remain pending. Wyoming's single 10 m pass measured 146.154296875 m of qualifying return on lidar, 3.845703125 m below the threshold. The Valley County discretion card is a 10 m result only. Neither is a pass.

The two compressed ledgers record cell-level parcel, block and layout outcomes. Known variants point to their earlier sources, including the other western block and lidar lanes. The search conservatively counts records in earlier published seed inventories as known. New review layouts sharing lots are collapsed transitively. Each card uses one actual layout, and variants keep their own verdicts. The local travel supplement uses the existing Getting there module and its pinned sources. None of the original deck or travel records change.

## Replay

Run `python scripts/snowrecon_fs_edge_corners.py` from the repository root with the existing state PAD-US archives and TIGER caches, the GIS Python dependencies and openpyxl. The builder uses live parcel services and the original lidar audit modules. Source changes can alter a rebuild. The supplemental overlap references require the three commits listed in report.json. Temporary windows and the cumulative meter live under `.west/edge`. Retain the meter when resuming. Run `node scripts/research_inventory.cjs --tabs` to refresh card counts. The offline checks are `python -m pytest tests/test_fs_edge_corners.py` and `node tests/fs_edge_corners_browser.cjs`.
