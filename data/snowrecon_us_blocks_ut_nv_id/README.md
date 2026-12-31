# Utah, Nevada and Idaho block comparisons

This is a terrain comparison within 20 existing Plot Swipe cards. The parent tier, R0 fit and lidar claim stay in place. A terrain assessment of pass in the layout ledger does not establish availability, common ownership, buildability or legal access.

## Read the packet

- `scope.json` pins the 20 original verdict rows, in descending return order. Each comparison uses its parent's exact floor, including Elko. No fit is calculated here.
- `adjacency.json` records the service, observation date and every parcel contact returned for each parent lot. The same neighbour can touch more than one parent lot. Contact length means shared edge length for a line and perimeter for a polygon overlap. Area and length are projected square metres and metres. Corner contacts count in the inventory but cannot connect a layout. Repeated or placeholder IDs retain each contact and are excluded from extensions.
- Bonner equality is computed in memory using the existing comparison policy. Only the relationship survives. The Nevada and Utah sources expose no usable ownership comparison. Their multi-lot layouts remain contiguity tests. A single verified footprint can simplify an unverified combination. The opaque block ID hashes the sorted footprint IDs only.
- `land.json` records the non-private PAD-US fee intersection by lot. The shared strip test accepts edge slivers up to 5 m. Larger or interior intersections require review. Distances to Forest Service or BLM geometry use a local envelope, so a missing distance means no nearby geometry recorded. `corners.json` pairs that lot-level evidence with the highest measured elevation on each fully covered footprint. This does not locate a ski route on public land.
- `layouts.json` indexes the connected subsets containing at least one parent lot, plus the parent comparator. All one-to-three-lot combinations on the parent-contact graph are considered. Only documented common ownership extends the search to four or five. A union with multiple polygon parts is excluded before terrain evaluation. Missing windows, unavailable hosts and disconnected footprints retain explicit reasons.
- The #406 evaluator uses 1 m USGS windows on its 3 m working grid, TIGER road distance, 15–25° return, mapped transport and capacity. Sustained steepness becomes a warning only when the cat and return lines both clear it. Discretion retains the measured shortfall. Road reach does not imply a right or winter service.
- `sites.json` records the comparison and the best eligible layout by the #406 preference for up to three lots, road connection, return, fewer lots, road distance and capacity. A single-lot simplification can qualify even when the unverified parent has more return. Compare the actual numbers. When a parent cannot be rerun, earlier lidar is labelled separately and never used to award an improvement.
- `travel.json` uses the shared airport and population-center snapshots. `handoff.json` lists only eligible improvements for follow-up. Alternative owner type, deed limits, easements, access, winter service, sale and resort status remain unknown. No outreach. No new claim or lead.

## Reproduction

Run `scripts/snowrecon_blocks_ut_nv_id.py` with one stage at a time in a fresh lane scratch directory. Use `collect`, `roads`, `land`, `acquire`, `retry`, `bonner`, `travel`, `compute`, then `publish`. The run used concurrent downloads with a common locked reservation counter. Retry used existing product URLs for the early catalog failures and the non-COG response. The dedicated Bonner window covers the only additional edge-connected same-owner lot. Order and source availability can affect which windows fit. The byte cap is 2 GiB across all stages. The guard stops below 5 GiB free. Source windows and scratch geometry are not published.

Use the offline tests in `tests/test_blocks_ut_nv_id.py` and `tests/test_neighbour_evidence.py`. The browser test `tests/blocks_ut_nv_id_browser.cjs` opens the 20 parents at both widths and checks persisted votes and comment pins.

## Run record

The 38 parent lots yielded 376 contact records across 20 parents. Wasatch had 37 distinct external parcel IDs, up from zero in the source inventory. All 510 Wasatch comparisons were measured. Bonner's additional same-owner edge pair returned 82.2421875 m. The other same-owner extension touched only at a corner.

There were 2,111 unique footprints and 2,113 footprint/floor comparisons. Of these, 1,494 were measured, 45 had disconnected geometry and 574 require retry. The unresolved records comprise 449 incomplete windows, 78 catalog HTTP errors and 47 non-COG cases. No measurements were propagated between layouts. Thirteen parent layouts could be remeasured.

Six Utah single lots qualified independently. This simplifies acquisition without demonstrating better skiing. In particular, Weber 230070023 has 158.39599609375 m of return versus 180.8717041015625 m on its parent. Three of the six comparisons still have unresolved alternatives. The remaining parents split into ten pending, three with no better eligible layout and one without eligible neighbours.

The common meter reserved 2,056,864,457 bytes including retries. During the last Morgan retry, free space on the shared disk briefly fell to about 4.5 GiB. The guard interrupted processing. The original service failure remains in the ledger. Offline computation resumed above 5 GiB and finished with 8,566,571,008 bytes free. No further downloads were made.
