# Run 162 verification

Run `python scripts/check_snowrecon_r162.py` for the offline audit. The checker expands the post-trim edges in each small block, looks up each ordered group of one through five indices and checks all 49,608 outcomes against the native lot samples. The large search areas are bounds and lift searches only. No area over five lots is a site.

## Ledger guide

- `scope.seed` and `scope.proofs` refer to the Run 161 land and recheck ledgers. `graph.membership` links each permitted lot to the block indexed in `rows`. `scope.noRemainder` identifies the 15 completely covered lots. See `evidence` for each original overlap and remaining area. `scope.proofBlocks` lists all components when a proof spans a split.
- `rows` uses metres, centimetres for snow, and square metres for land. Unproven road distances are observations only. Outside means complete coverage through 1,000 m. A distance beyond the surveyed radius is not certified as the nearest road. The atlas counts the 366 components by town and block band and excludes the overlapping residual areas.
- `subsets` stores edges and native samples in lot order. Any member without a complete bound leaves the group unresolved. Otherwise the ceiling is the largest hi minus the smallest lo. Below 140 m the gap is 145 minus this ceiling. Remaining groups are in `trials` by block and ordered indices. Each vertical triple gives actual, limit and shortfall in metres.
- The frontier is ordered by measured gate shortfall divided by its limit, using a 30° pitch range. Ties use fewer lots then the trial reference. Replayed site hashes are unique. Rejected lift lines have diagnostic returns only. Road distance, travel, live snow, sightlines and return use the marked lift base. Parcel identity and operating-company relationships remain unresolved.
- In `continued`, rows are finite endpoint pairs that reached the profile stage. The 3,000 cap counts fitting pairs only. No pair survived. The three missing endpoints on the 717-lot block are unresolved. No cover could be selected. The other 46 residual areas were exhausted by the earlier relief or snow screens.
- The two previously incomplete groups of referrals are in `holds.gaps` and `holds.groups`. Partial coverage was never filled. Before any acquisition compare the saved Run 159 empty-key inventory and the original file dates with the first Run 159 product commit 0626c9266.

## Source replay

Use the original private cache inventory and verified Run 160 whole-lot extraction. Use a dedicated SNOWRECON_SCRATCH directory for the tile index and geometry. Never put archive paths in the repository. Keep existing shared caches. Replay against the frozen inventory because later tile acquisitions can affect which keys are missing.

1. In snowrecon_r162 run controls, source, layers, inventory, climate, land_screen, components and coarse offline.
2. Only road_stage and terrain acquire GSI keys. Check the planned budgets, free space and pinned responses. Then run screen.
3. In snowrecon_r162_fit run grids, continuation, profiles and atlas.
4. In snowrecon_r162_report run collect, frontier, enrich and seal. Verify the scoped privacy digest and run the Python checker and browser tests.
