# Montana queue A · 1 January 2027

[Phone page](index.html) · [Ravalli field note](../report-ready/ravalli-163.md) · [MT96](../report-ready/mt96-157.md)

## Scope

The immutable #696 inventory has no explicit rank field. Filter the 165 pending keys in file order and take positions 1–90 inclusive, leaving 91–165 to the other lane. Within the split use the smallest absolute distance from 150 m among the archived return, vertical and relief measurements, breaking ties by position. The queue retains all original measurements and source paths. The ledger currently contains 24 measured, one without R0 and 65 deferred. Seven tied layouts in the same chain were deferred to cover the triggered block search. The next rank by priority is 83.

Eight connected additions to rank 51 fit the five-lot limit. Two coincide with ranks 49 and 52. The others use internal identifiers 101–106, outside the rank namespace. These six plus the 24 measured ranks use the 30-layout budget. MT96 is a separate mandatory control. Each addition is judged independently. The 5–10 m trigger on the other measured layouts already encounters the five-lot ceiling. The smaller Ravalli pair has a geometry and floor check only.

## Evidence

- [Service retry](services.json) and [crossings](walk.json). A redirect is preserved with its final HTTP response. Public ownership does not imply travel rights.
- [Original and new figures](queue.json), [block comparisons](additions.json), [same-block flags](flags.json) and [additional flags](addition-flags.json). Block identifiers are local to this run. The historical ranch classification comes from the five corresponding public type flags in data/snowrecon_us_close66/370.json. Direct comparisons use in-memory normalized entity and complete mailing tuples only.
- Each regional directory contains source polygons in geographic coordinates, the per-source width and depth audit, retained polygons in EPSG:5070, and footprint fits. Native window metadata and cell identity checks are in native.json for measured groups. The extra directory combines retained eastern lots with the individual extensions.
- [Cross-zone grid](chain/native.json) records the published, reconstructed and exact-sample hashes separately. All component hashes reproduced. Warping the combined footprint using exact inverse-projected centres resolved the edge sampling discrepancy. This is an independent replay with unchanged maximum returns. The original combined hash remains unresolved.
- [Source log](requests.json) stores query digests only. [Meter](disk.json) includes the [replay run](replays-disk.json) and the final untrimmed boundary check. No shared cache removal.

## Reproduction

Offline rendering uses `python scripts/snowrecon_publish_mt111.py build`. The browser test is `node tests/mtqueue111_browser.cjs` with Playwright and Chrome. Run `python -m pytest tests/test_mtqueue111.py` for the frozen audit.

The original collection sequence below requires a fresh output directory, local project caches and the same free public services. Each stage uses the project Python environment. Collection is unnecessary for rendering or tests.

```sh
python scripts/snowrecon_mtaccess111.py services walk control
python scripts/snowrecon_mtqueue111.py prepare masks
python scripts/snowrecon_mtnative111.py north small south east chain
python scripts/snowrecon_mtmeasure111.py small north south east:49:51
python scripts/snowrecon_mtblock111.py neighbours extensions follow
python scripts/snowrecon_mtmeasure111.py east:52 extra chain:76:77:78:79:80:81:82
python scripts/snowrecon_mtsite111.py resort
python scripts/snowrecon_mtroutes111.py
python scripts/snowrecon_mtsite111.py land roads overlay
python scripts/snowrecon_publish_mt111.py clean
python scripts/snowrecon_mtblock111.py original
python scripts/snowrecon_publish_mt111.py clean build
```
