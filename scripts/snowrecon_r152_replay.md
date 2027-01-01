# Run 152 replay

The ordering and verdict rules were committed at 3a55efad and the scope at 8bd304a1. The two original lane 5 components are 6304 and 13679. The conservative tile ring remains reserved even after the lane 5 push. The second check reads the full pushed report at 7e018d77 and rejects any intersecting hash. It includes route crossings and neighbours. The nine old configurations are calibration only.

Run the offline checks from the repository root.

```sh
python scripts/check_snowrecon_r152.py
python -m pytest -q tests/test_snowrecon_r152.py tests/test_snowrecon_sweetgrass.py
node tests/test_snowrecon_r152.cjs
```

For a native replay use a clean private scratch directory, the original nine locally cached archives in the published archive manifest, the pinned Git objects, and the shared DEM1A, snow, travel and GSI caches. The scripts use the existing terrain environment with openpyxl. No archive downloader is provided. A new archive inventory is a different survey. Verify the original tile manifest before replay. The survey commands may acquire missing DEM1A keys with two workers. The report defaults to offline road evidence. The original survey used the entire road allowance.

```sh
export PYTHONPATH=scripts SNOWRECON_SCRATCH=/tmp/sr152 SNOWRECON_DEM_CACHE=/tmp/bst125/dem
python scripts/snowrecon_r152.py
python scripts/snowrecon_r152_measure.py
python -c 'from snowrecon_r152_measure import outer, jobs, sweep; outer(); jobs(); sweep()'
python scripts/snowrecon_r152_report.py
```

The outer audit verifies every requested tile against Run 151. It replays the four recorded geometries and the best control. For the other 62 it can check recorded attempts but cannot regenerate missing lot boundaries. A missing track has no pixel count. Blocks with partial terrain remain pending when a better unobserved line could change the verdict.

The frontier uses one measured return per block. It includes partial returns explicitly labelled unresolved. Its ten nearest entries use the independent native 16-grid replays pinned in the lane 4 ledger. All five new blocks with lift lines also have independent native traces. A zero road lower bound means unknown. The two-lot snow miss also misses the road gate, so the single-gate appendix is empty. No lookup plan was triggered.
