# Private parcel coverage · v20.90

[Phone view](../../docs/snowrecon_us/union90/index.html) · [County hashes and gaps](../../docs/snowrecon_us/union90/coverage.json) · [Prior terrain and five-station review](../snowrecon_us_coverage88/README.md)

This is the preparation-only backup while the shared S2-P extension awaits merge. No corridor search, parcel promotion or new measurement ran. The 16 five-station footprints stay near misses. Carbon’s recorded instrument remains in the manual batch. The earlier resort exclusions stand.

| Scope | Source rows | Counties | Search area km² | Uncovered km² | Trust layer km² |
|---|---:|---:|---:|---:|---:|
| Wyoming | 373,666 | 23 | 106,955.091 | 689.690 | 14,411.398 |
| Eastern Oregon | 105,768 | 6 | 25,965.652 | 205.665 | 848.744 |

The public statewide Wyoming 2026 service and the six county services used by #623 returned all expected unique rows. Wyoming had 21 without usable polygons. Oregon had none missing. Harney is included for coverage only because its two stations cannot establish an R0 floor.

## Reading the ledger

- County boundaries come from Census TIGER 2025 in EPSG 5070 after projection. The builder requests geometry to centimetre precision and only a row key for pagination. It repairs invalid polygon parts before union. Source record counts differ from clipped polygon part counts.
- Remove mapped public land using PAD-US 4.0 fee polygons excluding private ownership, plus BLM national SMA public polygons. PAD-US SLB and SDOL management are tracked separately inside the exclusions. State trust can supply a neighbour only. Overlapping layers are counted once in the excluded total. No easement layer was treated as fee land.
- Coverage gaps are the county remainder outside both mapped exclusions and parcel geometry. They can include roads, water or unmapped land. Search only the covered polygons. Neither a gap nor an agency code establishes private ownership. Later lot checks still require the separate 5 m tests on each source and the usual ownership and operating-area review.
- Carbon County required reversing the order of subtraction for the gap calculation after an overlay error. For numerical trust slivers, remove the residual polygon with a 1 mm margin and repeat the intersection check. The ledger records this extra cut in square metres. All 29 final trust intersections have zero area. The independent sequential overlay in Carbon was numerically unstable. Before the trust cleanup, checking the combined cut against individual fee and SMA layers returned residuals of 0.005806123238138848 and 0.1334305380793116 m² respectively. Recheck each original source on actual lots before using a boundary. These search masks do not certify title or exact legal boundaries.
- County SHA-256 values cover normalized little-endian 2D WKB. Regional manifest hashes cover the sorted county code, a space, the private hash and a newline for each county. Only the aggregate evidence is published. No source rows or union geometries are in the repository.

## Replay

Use the prior SnowRecon GIS environment, TIGER and PAD-US caches. Start with an empty lane scratch directory. Live service updates may change the hashes. The recorded run transferred 738,216,910 response bytes, with at least 10,824,359,936 bytes free before acquisition.

```sh
python scripts/snowrecon_union90.py get
python scripts/snowrecon_union90.py sma
python scripts/snowrecon_union90.py build WY
python scripts/snowrecon_union90.py build OR
python scripts/snowrecon_union90.py publish
python -m pytest -q tests/test_union90.py
node tests/union90_browser.cjs
node tests/coverage88_browser.cjs
```
