# Vertical and relief discretion · 1 January 2027

[Phone comparison](../../docs/snowrecon_us/ut109/index.html) · [Every in-band calculation](comparison.json) · [Calibration](controls.json) · [Catalog metadata](sources.json) · [Meter](disk.json)

**Zero class changes.** Of 130 calculations with vertical above floor or raw relief from 145 m inclusive to 150 m exclusive, 28 already receive discretion. The other 102 fail at least one additional gate. The occurrences are saved calculations across 25 files and can include multiple versions of the same site, coarse diagnostics and shadow runs. They confer no eligibility. No ranking, claim, tier or candidate was published or changed.

## Why both modes agree

The pinned common evaluator already accepts one exact floor, relief or return shortfall through 5 m. M1 reuses that evaluator after checking steep-route avoidance. The [M1b companion](../../scripts/snowrecon_search_gate2_m1b.py) keeps the production S2 and S2-P files byte-identical. Its decision function defaults to the pinned result. Explicit m1b=True compares a single vertical or relief miss and preserves upstream exclusions. A steep warning requires both clear routes. Road, capacity, transport and zero skiable acreage cannot receive a vertical exception.

For the comparison, two independently measured shortfalls count twice even when the common evaluator folds low relief into supported vertical. The double-miss fixture exercises that difference. No saved single-miss result changed. A pre-existing pass can only be carried through unchanged. The supervisor can consider activation separately after review.

## Scope and reproduction

The census pins merged #684 at 72f2f92fa0fb55e1bcaea440bd59105a8b6751d3. It scans 5,116 tracked JSON, GeoJSON and line-delimited JSON files including gzip. It verifies file identity against the tree before parsing and reads the pinned blob if needed. There were 21,291 saved gate vectors and 258 raw input vectors. Summaries without enough measurements for a gate decision are outside the numerical comparison. Each row gives the source, zero-based path, old and comparison classes, exact in-band miss and other failed gates. In gate names, floor means supported vertical, vertical means raw relief and intermediate means return. The changes array indexes changed rows only.

Use the [v21.08 environment](../ut108/README.md) plus data/ut108, data/ut109 and data/s2p90 on PYTHONPATH. Run cal109.py and compare109.py from the repo root. Both modes replay S2 and S2-P with M1 enabled. Sweet Grass surfaces together with floor 2236.420707153126 m, return 482.558837890625 m and vertical 804.4054647218741 m under steep review. Yellowstone Club remains excluded and last. All 70 lower-48 hashes match. No new overlap decisions. The shared width and depth fixtures use #668 directly.

## Remaining evidence

The [Summit triple](../../docs/snowrecon_us/discretion-ut/summit-CD-729-738-739.md) is closed on road reach. Its return ends 1887.695959284603 m from a road. None of 1,475 qualifying endpoints lies within 1 km. Rule 10 remains unresolved.

- [Summit CD-728 + CD-729](../../docs/snowrecon_us/discretion-ut/summit-CD-729.md) retains a 162.698974609375 m return, an 822.3593132917268 m road gap and 24 incomplete comparisons.
- [Cache 16-012-0001 + 16-012-0004](../../docs/snowrecon_us/discretion-ut/cache-16-012-0001.md) retains 20 incomplete comparisons, one in Cache and 19 in Weber.
- [Ruby 6510019](../../docs/snowrecon_us/manual-batch/ut-nv.md) remains in the unsent batch under steep review with operating control unresolved.

The 1 January metadata refresh checked the Summit, Cache and Weber public service catalogs and up to 100 newest ArcGIS search results per county. The recent Utah parcel and LIR layers for each county expose neither entity nor mailing fields. No new usable comparison source was identified. No feature records or registry requests were needed. For a live rerun use a new .west/nv90 with marker ut109-scratch and run sources109.py. The recorded meter includes item discovery and schema validation. Shared tiles were preserved.
