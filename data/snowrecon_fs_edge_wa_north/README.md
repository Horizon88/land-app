# Washington north · USFS fee edges

**No new verified pass or discretion site.** One five-lot Pierce County layout remains pending lidar. It needs a complete 1 m surface and title and access checks before being considered a lead.

## Coverage on 2026-12-30

- The 15 in-state PNW cells with a fitted R0 floor and centroid at or north of 47° N cover 1,947.029587682742 km of mapped boundary. Cell 346 contains no USFS fee edge. Cells 341 and 417 are outside the state. The latitude rule applies to cell centers, so some lots may extend south of the split.
- PAD-US 4.0 Washington Fee supplies USFS edges and non-private exclusions. TIGER 2025 AIANNH supplies tribal exclusions. The statewide Current Parcels service returned 6,434 records across cells with count parity for every batch. Boundary cells can share records. Four fields were requested, as listed in the [ledger](../../docs/snowrecon_us/fs-edge/wa-north.ledger.json.gz). Land use does not establish ownership. In particular, all 464 narrow public overlaps were withheld because private status could not be verified.
- 40 high-corner records led to 23 blocks and three unresolved Skagit IDs with duplicate records. Four outward adjacency steps allow connected layouts of up to five lots without clipping at grid borders. Six blocks extended outside their cells. The ledger records the acreage beyond the edge. All blocks use contiguity. Ownership and private status remain unverified.
- 130 selected layouts include 108 variants sharing previously reported lots. Of the 22 remaining layouts, 14 failed on the coarse grid, seven failed the return test on lidar and one needs a retry. The three coarse passes were all known variants. Counts are layouts, not distinct properties.

## Pierce County · FSE-309-WA-180C68A6D254C193

The 10 m screen ties road lot 0819131000 to upper lot 0819251000 and return lot 0819241001 via the connected assembly, also including 0819241000 and 0819361000. Both mapped routes avoid >35° cells on that grid. The sustained steep run is 150 m, with a 20-point penalty. The 159.32252669518152 m intermediate return remains a coarse estimate.

The USGS index returned partial coverage. A second window check still found 1,118,612 missing 3 m analysis cells on the buffered footprint. No lidar claim or verified tier was assigned. A mapped road contact provides no guarantee of legal access or winter service. The [handoff](handoff_dd.json) records all outstanding diligence. Getting-there uses the pinned [access sources](../../scripts/snowrecon_access_sources.json).

## Replay

Use the repository Python environment including openpyxl. Stage the same Washington PAD-US zip and national TIGER county and AIANNH archives used by the existing WA west and forest-edge builders. From the root run

```sh
python scripts/snowrecon_fs_edge_wa_north.py prep run screen ground heights rings ground routes lidar expand lidar publish
node scripts/research_inventory.cjs --tabs
python -m pytest -q tests/test_fs_edge_wa_north.py tests/test_fs_edge_corners.py
node tests/fs_edge_wa_north_browser.cjs
```

The adapter imports the integrated engine. The [report](report.json) records the matching engine revision, source windows, disk checks and lidar transfer meter. [Plan](plan.json) indexes every measured footprint and the pending retry. Shared claims reserve disjoint measured lot sets only. Scratch is confined to `.west/wan` for the scan. Run with a fresh scratch directory if source data changes.
