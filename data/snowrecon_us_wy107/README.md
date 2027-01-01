# Teton County · Five-station register

[Phone cards](../../docs/snowrecon_us/near-miss-wy/index.html) · [Station audit and 259 layouts](register.json) · [Native proofs](../snowrecon_us_overlap105/native.json)

All 259 distinct centroids released by the corrected #674 boundary replay remain **floor near misses**. Three cleared provisional S3. The fourth native check, 41171510003300, was already a near miss. It is stored separately as `prior_near_miss`. No lead, decision, score or tier change.

The register sorts by coarse return. The upper field records whether the upper test kept a route. No kept upper section means no qualifying upper figure. Per-lot depths and widths are independent for each source. All retained overlaps are at most 5 m in both dimensions. The station dictionary lists the ten complete July–June seasons and snow days per station. Each row gives all distances through 70 km, including stations outside 60 km.

## One station set

The five qualifying GHCN records are USS0010F30S, USS0010F02S, USS0010F29S, USS0010F23S and USS0011F02S. The regression has r² 0.9895205550133657. The nearest sixth, USS0010F19S (506:WY:SNTL), lies 61.924480741523425–62.02696297551882 km from the released centroids and 61.81129053143425 km from the earlier single. A sixth unique, complete GHCN SNTL inside 60 km would be necessary. No station was added.

R1/R2 diagnostic — not adopted — not a pass. Both fits appear beside each R0 result. The 1903.8568145907702 m crossing uses the five qualifying stations only. R0 vertical and capacity are unknown. The figures below use that diagnostic crossing.

| Dossier | Native return (m) | Diagnostic vertical (m) | Diagnostic capacity (days) |
|---|---:|---:|---:|
| [41171510003300](../../docs/snowrecon_us/near-miss-wy/41171510003300.md) | 159.459716796875 | 345.4800994717298 | 0.38734810396593844 |
| [41171520003000](../../docs/snowrecon_us/near-miss-wy/41171520003000.md) | 109.418701171875 | 274.88916015625 | 0.38619582974000755 |
| [41171510003100](../../docs/snowrecon_us/near-miss-wy/41171510003100.md) | 95.8763427734375 | 400.2745330654798 | 0.250529483018189 |
| [Pair with 41171520003600](../../docs/snowrecon_us/near-miss-wy/41171510003100+41171520003600.md) | 95.8763427734375 | 400.2745330654798 | 0.2488734807697213 |

## Snow context

SNODAS diagnostic — not R0 — not a pass. [Seven comparisons and archive probe](snow.json). Full-season depth and peak SWE remain `snodas: not_checked (noaadata.apps.nsidc.org, 2027-01-01)`. The archive answered byte-range requests for tar headers, but depth and SWE are individually gzip-compressed national grids without spatial window access. No whole-grid downloads. Missing values are null.

Separate context uses the existing western depth aggregates. Average days with at least 50 cm depth across December–March winters ending 2017–2026, restricted to complete cells within 5 km of each centroid at or above its crossing. Each cell uses mean 3DEP elevation on a 10 × 10 lattice. Sweet Grass and two qualified Wyoming controls use their own R0 levels. These are neighborhood comparisons, not full-season footprint measurements.

## Verification

[Source responses](sources.json) · [Operating checks and IRS digest](../snowrecon_us_wy99/checks.json) · [Zoning](../snowrecon_us_wy99/planning.json) · [Contacts](../snowrecon_us_wy99/rings.json) · [Meter](disk.json) · [S2 and S2-P replay](control.json)

The county page returned 404 and MVUM timed out. No access or title clearance. Rule 10 remains unresolved across the four layouts. The cadastral comparison uses the recorded tuple in memory. The operating screen and adjoining ledger come from the same 2026 Wyoming source. The parcel export and native hashes matched #674.

With the GIS environment and cached station and depth series, set `PYTHONPATH=scripts:data/gate76d`. In fresh scratch run `python scripts/snowrecon_wy107.py audit terrain land snow title`, then `python data/s2p90/calibrate90.py > /tmp/wy107/cal` and `python scripts/snowrecon_wy107.py publish`. Public responses can change. Run `python -m pytest -q tests/test_{wy107,overlap105,wy99,private90,search_gate2,gate2_private}.py data/s2p90/test_private.py` and `node tests/wy107_browser.cjs`.
