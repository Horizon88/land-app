# Run 157 offline replay

Use the Run 156 Python environment with the same pinned whole-lot archives, road cache, map layers, access sources and DEM1A tiles. Use a fresh private scratch directory. Preserve shared tile caches. No registry data is required.

1. Set `PYTHONPATH=scripts` and `SNOWRECON_SCRATCH` to the new directory. Run `python -c 'from snowrecon_r156_scope import parse_one; parse_one("01404"); parse_one("01205")'`. These parsers check archive bytes and hashes before reading whole geometries.
2. Run `python scripts/snowrecon_r157.py` and compare the frozen subsets to the committed copy. The fixed-line controls must reproduce, including the original 美瑛 surface hash. Run `python -m pytest tests/test_snowrecon_sweetgrass.py`.
3. Run `python scripts/snowrecon_r157_land.py`. The wider mask covers both towns. Check the reserved lane against the commit in the report builder. The R4 adjacency, eligible lot groups and earlier holds are frozen. External contacts are evidence only.
4. Build `clang++ -O3 -shared scripts/snowrecon_r157_pairs.cpp -o "$SNOWRECON_SCRATCH/pairs.so"`. Run `python scripts/snowrecon_r157_search.py`. Four local CPU workers use cached rasters. This step makes no GSI requests. Discard only your own checkpoints before changing inputs.
5. Run `python scripts/snowrecon_r157_report.py` with all pinned road tiles cached. The report stops if a same-component pair reaches 75 m or a possible fit needs station review. Run `python scripts/check_snowrecon_r157.py` and `node tests/test_snowrecon_r157.cjs`.

The first batch checked the global and local diagnostics in source order. The second ran the full frozen priority order, added the same-component bound and compared every prior field. The final report replayed 44 shapes again, for 15,412 searches in total. No qualifying lift was found. Earlier diagnostics with no length-eligible pair use the full sampled elevation span. Where a new length-eligible pair appears, the length-qualified gain can be lower than that span.

Only the 44 replays are survey cards. The ledger includes every subset, even those with no pair. A same-component maximum is an upper bound over the sampled pairs, not a buildable line. Component diameter can rule out a 300 m line independently of elevation. Missing pixels keep the whole subset unresolved. No snow, road or return credit is assigned to a failed diagnostic. Road and travel distances on the cards refer to rejected endpoints only.
