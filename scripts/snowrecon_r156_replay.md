# Run 156 replay

The offline publication check is `python scripts/check_snowrecon_r156.py`. The frozen scope and all decisions ship with the branch. Run the browser test with `node tests/test_snowrecon_r156.cjs` in the SnowRecon Playwright environment.

## Survey reconstruction

Use a fresh private scratch directory outside the repository. Set SNOWRECON_SCRATCH to that directory and PYTHONPATH to scripts. Keep the existing pinned shared caches. Reconstruction needs the Run 145 survey sources, the Run 155 controls, the lane 5 OSM extract and the published lane 8 commits. It also needs the seven-distance builder sources, including openpyxl. Never substitute another archive for an absent pin.

Run from the repository root after checking free disk. These steps use cached tiles. The offline road step must reproduce the recorded distances. Stop on missing inputs.

```sh
python -c 'from snowrecon_r156_scope import parse_one
for code in ("01404","01229","01408","01463"): parse_one(code)'
python -c 'from snowrecon_r156_scope import *; assert freeze()==read(SCOPE)'
python scripts/snowrecon_r156.py
python scripts/snowrecon_r156_growth.py
python scripts/snowrecon_r156_native.py
python -c 'from snowrecon_r156_roads import *; roads(read(T/"measured"),False)'
python scripts/snowrecon_r156_report.py
python scripts/check_snowrecon_r156.py
```

The 99 original footprints have no recorded base in the compact Run 146 ledger. The freeze checks all intersecting live snow cells. Replay recovers each base with the original lift search and requires the exact source deficit. The word “void” in the old queue describes its coarse prescreen. Original sets here have zero missing native pixels.

A shape can grow from several originals. The sets table counts each union once. The rows table retains every link. Connected additions include point contacts and mapped strip links within 5 m. A link never waives the 10 m lift clearance. The land stop means clearance, and short means horizontal length. The steepness diagnostic uses the D8 downslope run on a 3 m grid. No lift qualified for CR-B, a cat route, a return or full runout analysis.

The published lane 8 restack at 9e33ce8d4d85f436928eb6ab17098853fb40f1c6 has byte-identical census and lot files to the original scope reference. Archive availability is a snapshot. A newly verified archive requires a separate survey.
