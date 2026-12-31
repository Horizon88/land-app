# Replaying the land-first survey

Run from the repository root with a fresh private SNOWRECON_SCRATCH directory, the verified B71 archive, road, OSM and climate caches, the six pinned Copernicus rasters in /tmp/book95 and the Getting There source cache. Preserve shared tiles. Do not reuse scratch across graph changes. The committed census freezes the starting cache inventory and queue. Run 150 appeared after the first census. Removing its 23 eligible lots split one deferred component into six. All 402 ordered footprints and their terrain inputs remained identical.

For an offline rebuild with the original inputs, run these stages in order, each in a fresh process.

```sh
for step in parse osm_layers osm raster prepare osm_index layers screen graph4 historical loss bounds4 census4
do
  python3 scripts/snowrecon_hok_b71_r4.py "$step" || exit 1
done
```

Check the census before proceeding. The 40 km geodesic circles include a 1 m chord guard. The edge ledger records area outside that guarded boundary, with whole lots retained for screening. A shared edge or a positive overlap without a 2.5 m interior radius connects lots. A13 private-plan, A12 agriculture and farmland, A09 and A29 intersections are in square metres. Title remains unknown.

The coarse 10 m grid uses a bilinear DSM, full interior squares and an eight-neighbour 15–25° return. The drop and the best sampled lift are ordering estimates. Only area and inset diagonal eliminate blocks at this stage. View is sampled from the interior witness, distance bands from the centroid. The 18 m halo on complete native coverage supplies a ceiling, since averaging and interpolation cannot exceed the underlying elevation range. Incomplete surfaces do not supply a ceiling.

Only the explicit fetch and roads commands below can request new GSI data. Use the published caches to replay without downloads. Keep the original key inventories in the dedicated cache for the budget audit. Do not run the two commands concurrently.

```sh
for step in fetch fits exploratory votes4 covers4 replay_covers native4 roads replay4 terrain4 land4 margins4 build
do
  python3 scripts/snowrecon_hok_b71_r4_report.py "$step" || exit 1
done
python3 scripts/check_snowrecon_hok_b71_r4.py
node tests/test_snowrecon_hok_b71_r4.cjs
```

The optional exploratory stage uses the published ledger to reproduce the 371 cache-only lift diagnostics collected while the ordered queue was downloading. They do not enter the verdicts. The last DEM key went to an incomplete block. The two 200-line truncations were reopened through 323 and 371 fits. The ordered native queue has no truncated fit lists.

Each candidate keeps the original lift, base and 3 m reference return inside the cover, then reruns the sixteen grids within that smaller boundary. The independent solver checks every selected cover and the ten closest return misses. The site maps show the lot count preference and a separate closest-road alternative. Two of the seven road-review geometries appeared in the first survey. None gets a pass, rank or title clearance. Road distances run from the base to a confirmed GSI centreline. Modelled cat approaches are terrain paths only. There is no verified drivable connection, so facility distances are straight-line. Potential avalanche releases use the Run 143 D8 screen. A connected catchment must close before the analysis boundary without touching voids. Field safety, permission, winter operations and title remain unverified.
