# Reproduce the terrain-first survey

Use the existing SnowRecon geospatial environment, the Run 145 archives and tile caches, and an empty private scratch directory outside the checkout. The acquisition inventory is frozen. These commands require no new remote requests. Preserve the shared cache, especially the Run 145 snapshots in ~/.cache/snowrecon/r145.

```sh
export PYTHONPATH=scripts
export SNOWRECON_SCRATCH=/tmp/sr146
export SNOWRECON_DEM_CACHE=/tmp/bst125/dem
df -h .
python scripts/check_snowrecon_r146.py
python scripts/check_snowrecon_r146.py --native
```

The native option checks all 468 lift-window tile hashes, the five coarse controls, three native controls and the fixed 共和町 miss. It reconstructs the highest ten returns from pinned archives and compares the batch solver with the original CR-B solver at the selected stations. These are overlapping configurations. No separate site inference follows from the ten rows.

## Full local build

1. Run `python scripts/snowrecon_r146.py` to reconstruct the graph queues, controls, coarse bounds and free-base lift checkpoints. Scratch temporarily contains private working copies of the original parcel records. Never commit scratch.
2. Run `python scripts/snowrecon_r146_batch.py` with a C++17 compiler. This evaluates each distinct base among the first 200 fitting pairs per configuration on all 16 grids.
3. Run `python scripts/snowrecon_r146_map.py` for the survey map, then `python scripts/snowrecon_r146_report.py`. The report is specific to this zero-pass snapshot and stops if a configuration needs road review. It reads the dated forest source audit rather than making live requests.
4. Repeat the checkers, focused pytest and `node tests/test_snowrecon_r146.cjs`. Delete only the private Run 146 scratch.

## Ledger

Use Run 145 census lot digests in ascending order after filtering to null stops. This is also the index order of the coarse and native bound arrays. To reconstruct sets, call the Run 145 queue enumerator, then `queues`. The two input lanes exclude everything already measured. For each group take the lowest minimum and highest maximum from its lot rows. Their difference is the optimistic connected return bound. Each coarse row contains low and high metres, UTM 54N west, south, east and north, then a Copernicus fallback flag. The 18 m halo is for elevation sampling only. For a safe upper limit on lift length use the diagonal of the combined rectangle inset 10 m on every side, capped at 1,200 m. Limit gain by relief and by the maximum pitch of the average line, 27°. These independent upper bounds can overestimate what a single real line achieves. No group was excluded by the rectangle.

The initial coarse estimate alone never disqualifies land. Of the earlier queue, 3,095 low estimates contradicted the prior native range. These were measured after the higher estimates. For the earlier void lane, native samples inside each parcel distinguish missing coverage from missing halo only. A completed native range uses all finite halo pixels, since averaging and interpolation cannot exceed their extrema. Null ranges retain the first incomplete member's coverage in the coverage dictionary. The 347,559 proven low drops and 191,595 unresolved low estimates can be reconstructed by combining the coarse and native bounds as above. Each of the remaining 47,941 groups has one row in the ledger. No exact ties in the first two ordering fields required view or lot-count tiebreaks.

Rows start with lot indices, coarse drop in metres, nearest centre km, input lane and outcome. For a lift stop the following fields are positive shortfall, explicit limit and diagnostic value when supplied. Short means distance below 300 m, land means clearance below 10 m, cross means excess above 8°, pitch means excess beyond 0–30°, and lattice points requires two. Gain requires 80 m. Average requires 8–27°. Void rows give the affected index and native coverage ratio.

Fit rows continue with total fitting pairs, distinct tested bases, maximum median, selected median, p25, votes, grade summary, base point and elevation. Match the last two fields against snow records. The selected station maximises the weaker of the two vertical margins, then median, votes and original order. Grade uses the reference CR-B track and a length-weighted mean and p90. For comparing viable returns prefer means of 15–25°. No station was within discretion. No road reach, cat route, winter access, avalanche runout, resort affiliation or title clearance is claimed.

The batch solver propagates the maximum reachable peak on the strictly increasing in-band graph, then propagates each legal drop down the runout graph to a fixed point, including flat cycles. Each base receives the largest drop reachable from its valid 10 m connectors. The original solver traces the selected reference path. This leaves the lift search, connector inequalities and grading unchanged.

## Terrain map

The fall lines are sampled indicators. Each uses a 33 by 33 cell lattice, native where pinned, then cached GSI, then the verified Copernicus surface. A monotone segment along a row, column or diagonal must span 150 m vertically and average 15–25°. Among qualifying segments select the greatest screened length. For the 20 nearest cells, outside_m reports the remainder of that segment outside screened lots. No distance ties required a view comparison. Infrastructure distances refer to mesh centres. Cells have no legal lot boundaries or independent decision state. Use the ten closure links for the original survey cards in Plot Swipe.

Hectares count each category's clipped union within each potential cell. The land flags are first stops from Run 145. The assembly overlays can overlap one another. Unknown or unmapped areas never count as clear. The forest breakdown relies on the official maintenance notice and the local OSM check, neither of which can prove a negative polygon intersection. No holds were released.
