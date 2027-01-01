# Boise Front and West Mountains · 1 January 2027

[Phone report](index.html) · [Measured layouts](results.json) · [Queue](inventory.json) · [MT-O19](../report-ready/mt-o19-native.html)

## Ordering and scope

The source of the 805 pending layouts is the [Front ledger](../king101/Front/layouts.json). The later northern and southeastern inventories cover different counties. Rebuild positions from pending_lidar rows by preferring up to three lots, decreasing complete corridor drop, decreasing lot count within a tie, then the existing key. The calibration ratio is constant. The 90th-percentile screen uses the entire corridor, with no mask clipping or bottom elevation test.

We treat the two previously measured complete corridor ranks, 1 and 5, as the prior blocks. Their 264 pending alternatives stay separately identifiable. They have no inferred native result. Positions 14–28 cover corridors 6 and 16. All fifteen are positive-edge sets from the same-record adjacency ledger. V labels are local identifiers in sorted source-key order. For each lot the earlier source-by-source widths and depths permit keeping the whole polygon. The current geometry was checked against the earlier area plus allowable overlaps. Public land maps are not surveys.

## Measurement and limits

Native grids are USGS metre samples. The endpoint search uses the standard 3 m analysis grid in UTM 11. All unrestricted maxima fell below 145 m. A second calculation using the same endpoint population checks the three below-floor starts. The full seven-field travel record, unrestricted terrain, eligible return and road distance are separate in results.json. D8 and route geometry apply to unrestricted lines only. None warrants a site dossier.

Oregon grouping combines the original eastern corner index and the recovered corner observations only. Each row uses the zero-based index in its stated source. Grant County recorded comparisons ran in memory on corner lots and nearby geometry. The ledger preserves point contacts separately. Groups are connected components of positive matching edges touching observed corners. They are neither whole holdings nor selected sites. Other counties have no verified recorded field in the inventory. The seven known exclusions sort last. Ownership of unresolved rows cannot be assumed.

## Offline verification

    .venv/bin/python scripts/snowrecon_publish_front117.py build
    .venv/bin/python scripts/snowrecon_publish_o19_114.py build
    .venv/bin/python -m pytest -q tests/test_front117.py tests/test_o19_114.py tests/test_o19_115.py tests/test_onward116.py
    NODE_PATH=.west/node_modules node tests/o19_114_browser.cjs

The [run log](../report-ready/o19/block/freeze/requests.json) covers Montana, Idaho and Oregon together. The [cumulative meter](../report-ready/o19/block/freeze/disk.json) overrides the inherited per-stage default. Collection and cleanup are separate from offline publication. Do not retry denied winter pages. Shared tiles remain in place.
