# Broadwater field notes · 1 January 2027 UTC

[Phone report](../../docs/snowrecon_us/report-ready/mt-43159405-163.html) · [Tables](../../docs/snowrecon_us/report-ready/mt-43159405-163.md)

The original and northern pair are alternatives on one recorded block. The extended comparison retains both. No changes to tiers, decisions, scoring or public access status.

- [Evidence](evidence.json) records map sources, listing-page outcomes, the two approaches, endpoint distances, D8 segments and run checks. [Earlier source details](../snowrecon_us_mt163/sources.json) supply station comparisons, permit extents, conservation layers and sale snapshots. [GLO metadata](../snowrecon_us_sale_title/glo.json) covers only a limited set of cases. Section contact cannot establish a conveyance. The DNRC complete record comparison counts distinct recorded identities, not beneficial interests. The two accessible broker indexes were searched for exact parcel identifiers. Regional references on a page cannot establish a listing match. Blocked sites yielded no sale evidence.
- [Parcels](parcels.json) records every contact for ten lots. Only positive edges within one verified block connect. The same export supplied both sides. Public intersections were checked per source under the 5 m width and depth rule. No easement was removed. The two MSDI administrative designations overlap one another. Their areas must not be added.
- [Inventory](inventory.json) covers connected subsets of the two anchors and five other positive-edge neighbours, with at least one anchor and at most five lots, plus the two requested extensions involving a second-ring lot. The ranking uses the maximum native elevation less the layout floor and projected area as proxies only. Priority goes to requested extensions, both anchors, then smaller combinations of up to three lots before larger alternatives. The 31 pending rows have no new terrain verdict.
- [Results](results.json) maps opaque aliases to public geometry keys and retains route traces, floor provenance, centre-based travel, exact stop distances and the four historical comparisons. The road gate uses the projected return stop. The seven distances in the new report use those stops, independently of the original centroid table. Higher capacity on an extension does not convey a right across the block.
- The approach starts with the straight gap. Dijkstra follows shared TIGER vertices to an S1200 junction within 10 m of MDT on-system geometry. The line stops at its first actual MDT intersection. The junction tolerance grants no crossing. The full road trace was checked against S1400 at 1 cm tolerance. Crossing aliases X are local to the approach. An authorized highway polygon cannot determine access to the side road. Winter coverage on the highway cannot be transferred to the preceding segments.
- The D8 screen traces 30–50° cells inside each footprint, using surrounding native elevations and the first cell inside a 50 m descent buffer. Positive height above the corresponding route point reproduces the original counts. First-entry and route drops are reported separately. USFS 2024 tree cover uses nearest-neighbour sampling. This is not a path atlas.

## Reproduction

Use the SnowRecon GIS environment and shared caches. The report and tests are offline.

```sh
export PYTHONPATH=scripts:data/gate76d
python scripts/snowrecon_mt163.py report
python -m pytest -q tests/test_mt163.py tests/test_broadwater114.py
node tests/mt163_browser.cjs
```

The live survey used isolated scratch under `/tmp/sra114` and the existing request meter. The stages in `scripts/snowrecon_broadwater114.py` are a record of this run. Do not repeat denied listing requests. After initialization, the initial survey and grid check preceded both control measurements. The desk, verify, sale, map inventory, roads, crossings, approach, forest, TIGER, static and flow checks preceded selection. The extend, plan and replay stages use the same native grid. Publication checks the MT96 and Sweet Grass controls, the pinned Ravalli stop artifact and the output of `data/s2p90/calibrate90.py` before writing the ledgers. Total metered response bytes were 195,691,416. Minimum free space before requests was 13,077,037,056 bytes.
