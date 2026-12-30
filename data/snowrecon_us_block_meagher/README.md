# Meagher and Shoshone • 30 December 2026

These are alternatives and sensitivity checks on existing cards. The Shoshone trio is published as discretion after review. Other tiers and shared gates stay unchanged. See [all 14 follow-ups](pending.md) and [the complete retry plan](plan.json).

## Meagher

Prefer adding **47169618101010000** to **47169617101010000**. Adding 47169608101010000 as well buys more capacity but no extra return or road reach. The three-lot option has the longer steep run. Both alternatives clear the cat and 15–25° return checks at the R0 floor of 2076.8768672594915 m.

| Footprint | Above floor, m | Return, m | Longest >35° run, m | Gap to road, m | Private route to road, m | Approach to winter service, m |
|---|---:|---:|---:|---:|---:|---:|
| Original | 275.8040409436335 | 170.2529296875 | 19.970562748477143 | 41.688383943457055 | disconnected | 13371.956979975952 |
| [Pair](../snowrecon_us_due_diligence/BLOCK-47169617101010000+47169618101010000.json) | 510.2881718030085 | 192.23193359375 | 19.970562748477143 | 0 | 1083.587878478679 | 15038.78891951332 |
| [Three](../snowrecon_us_due_diligence/BLOCK-47169608101010000+47169617101010000+47169618101010000.json) | 510.2881718030085 | 192.23193359375 | 50.911688245431414 | 0 | 1083.587878478679 | 15038.78891951332 |

The approach starts at the road nearest the layout. Its starting point moves when the footprint changes. The private route and the approach are independent measurements. Do not add them or assume the local road is open. The nine approach segments leave public use and winter service unresolved. The comparison uses the #406 original window. An earlier original run measured 170.25537109375 m.

One ranch entity was found across the three lots. PAD-US maps 0% conservation easement on all three layouts. The full state layer and the archived NCED map show no footprint hit on the two alternatives. The live PAD service returned a quota error. The Montana subsurface map records a federal mineral intersection on 0.016881550934325508% of the added lot. Verify it against the deed. Public boundary depths of 0.2753654963807662 m (PAD) and 0.12577411451720483 m (state) are within the 5 m survey tolerance.

## Shoshone

[Three-lot evidence](../snowrecon_us_due_diligence/BLOCK-43N07E010200+44N07E250200+44N07E360200.json) • R0 floor 1346.7334842617952 m. The center measurement clears all other gates. Keep **discretion**. The previous 150.3812255859375 m result and the favorable shifted result do not determine the decision.

| Offset in source cells along each axis | Return, m | Result |
|---|---:|---|
| −1 | 150.8636474609375 | Clears the terrain gates at this placement |
| 0 | 149.9532470703125 | 0.0467529296875 m short |
| +1 | 148.87646484375 | 1.12353515625 m short |

The grid experiment shifts the #406 read windows and the origin of the 3 m analysis grid by one 1 m DEM cell in both column and row. Positive means east and south. Each read clips to its tile and retains georeferencing. The parcel, R0 floor and gates are fixed. A separate source-only control holds the destination grid fixed and returns 149.9532470703125 m at all three placements. Files with `_grid` contain the placement experiment. Files with a numeric suffix contain the control. Each center test compares every metric with #406.

One company or LLC. No mapped conservation overlap. The 1.9978622475250314 m public boundary overlap needs survey verification. The existing county assessment for these exact lots leaves winter and legal access unknown.

Both sites have unresolved recorded terms and sale status. The repository search found no matching listing. The land could still be for sale. The recorder, patent, mineral, exchange and road sources and failed queries are in each evidence file. The two existing road requests remain unsent. The published resort screen covers the originals only. Added lots still need review.

## Reproduction

Use the repository Python geospatial environment, cached TIGER 2025 county roads including Morgan UT, and the pinned Montana PAD-US archive. The merged #406 module supplies the measurement and ranking functions. The original revision fb133737 and the merged version have identical layout, adjacency, window and travel data. The two retry passes repeat failed catalog calls only. Rerun the last step after all downloads. The source script checks an exact layout ledger before taking measurements. The ledger is local to these comparisons because overlapping variants are not separate claims on new sites. Pending rows retain their own R0 fits. Each result references the window stems in windows.json or the adjacent per-window product records. The meter includes failed reservations and geometry requests. The disk guard applies before each COG range request.

```sh
python scripts/snowrecon_block_meagher.py fetch measure phase
python scripts/snowrecon_block_meagher.py pending
python scripts/snowrecon_block_meagher.py pending retry
python scripts/snowrecon_block_meagher.py pending retry
python scripts/snowrecon_block_meagher.py run publish
python scripts/snowrecon_block_context.py title context overlays winter segments state projects publish
python -m pytest tests/test_block_meagher.py
node tests/block_meagher_browser.cjs
```

The review uses the existing Plot Swipe cards, Getting there, Keep, Pass and pins. The retry table is diagnostic. A better alternative is a comparison within its parent row, never an additional published lead.

## Retry results and disk log

Of 1,177 unfinished footprint and floor combinations, 834 were in scope and 343 were left for other work. The five improved sites already had complete measurements. The remaining 14 sites yielded seven improvements across six distinct selected lot sets. Five improvements have complete comparisons. Two have additional outstanding alternatives. Seven sites remain pending.

The retry measured 243 combinations. The remaining 591 split into 318 with non-COG sources, 82 without complete buffered coverage in the acquired windows, and 191 dependent on a King County read that hit the transfer ceiling. Another 16 layouts on an Elko site lack an R0 floor and are outside the 1,177. No missing result was assigned a zero.

The 2 GiB meter reserved 2,147,461,434 bytes. The guard checked for at least 5 GiB before acquisition. Free space at meter initialization was 7,938,727,936 bytes. After network work ended the shared disk fell to 3.5 GiB during offline publication. Publication stopped, local derived grids were removed, and publication resumed above 9 GiB from saved route measurements. No shared DEM tiles were removed.
