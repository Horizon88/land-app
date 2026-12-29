# R2 shadow study

Open [Plot Swipe](../../index.html#snowrecon-r2-shadow). Each plot has its own R2 decision ID. Keep, Pass and pins are independent of live plots. R0 remains the only adopted snow fit.

Montana has 12 distinct groups from 13 qualifying #226 shadow rows. Nine sites have one parcel, two have two and one has three. The Meagher single and overlapping pair count once, represented by the exact pair from #226. The comparison from the SNODAS evidence file gives seven R0 passes, two failures, two unverified and one discretion at these same geometries. These are diagnostic comparisons. The 12 are not 12 new sites.

The two Ravalli sites do not share a parcel with the 14 groups examined in #272. Its regional lidar finding cannot establish access or return feasibility on these two sites. Straight-line distance to published winter service does not establish a plowed approach.

## Rebuild

Run `python scripts/snowrecon_r2_dossiers_mt.py` with the #226 cached parcel pages, screening ledger, PAD-US archives, TIGER roads and snow records. The stages are `reconstruct`, `winter` and `publish`. Reconstruct uses cached parcels to recreate the original 10 m grid extent and checks each computed drop and return against #226. Winter reads #249 service layers. Publish verifies the snow fits and writes the dossiers, shard and summary. Scratch is in `/tmp/sr205mt`.

## State shards

Use `scripts/snowrecon_r2_dossier.py` for scenario evidence. Each lower-case state JSON contains a `rows` array. See `mt.json` for the schema. Give every row a unique `R2-STATE-…` ID, `shadow_only: true`, a state, area, ordered parcel IDs, centroid, square metres, polygon and neighbour geometry collection. The optional embedded `profile_data` is the downloadable dossier. Do not include live decision flags. Superseded rows stay outside the swipe queue. The shared `summarize(folder)` helper counts installed shards by hypothetical outcome.
