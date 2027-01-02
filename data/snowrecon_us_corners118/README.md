# Montana forest corners · ranks 546–645

[Open the 129 layout cards](../../docs/snowrecon_us/corners118/index.html) · [Inventory](inventory.json) · [Full figures](screen.json) · [Lidar validity](validity.json) · [Travel distances](travel.json) · [Run totals](summary.json) · [Disk log](disk.jsonl)

**Resume at rank 646.** Both #738 inventory hashes matched. Four batches of 25 covered 100 blocks and 126 distinct lots. No previously measured block matched. The remaining statewide queue has 5,331 blocks. Five missing-grid checks from this batch also remain open.

| Outcome | Layouts | Evidence |
|---|---:|---|
| Five-station near miss | 83 | No governing floor |
| Weak fit | 10 | At least six stations, r² below 0.38 |
| Below proxy threshold | 31 | 29 estimated returns, no connected 15–25° return at ranks 573 and 600 |
| Missing cached grid | 5 | n46w110 at 559, 578, 597 and 626, n47w111 at 603 |
| Shortlisted / measured | 0 / 0 | No TNM request or native measurement |

The highest P90 estimate was 126.39718933917645 m at rank 622. The underlying coarse return was 135.8111572265625 m and the median estimate was 103.4490350643519 m. A missing grid gives no terrain verdict. With no measured clearance or trigger-band result, no additional block search, diligence package or summit photo was triggered. No site is being recommended.

## Inputs and limits

The offline inventory check found six corner identifiers in the parcel cache and no complete saved adjacency export. After that check, bounded DNRC parcel queries supplied the same-export neighbour comparisons and flags. The 61 improved lots and 22 high-value flags remain visible. Comparison fields stayed in memory. The inventory high-point fits are hints only.

For the missing public boundary layers, seven geometry requests recovered 25 state features and two BLM surface management features while free space exceeded 7 GiB. The first state ID query returned 404. Smaller spatial queries succeeded. PAD-US fee and TIGER tribal polygons came from cache. The #668 method tests each source for both width and depth against the original parcel. Larger intersections are removed individually, preserving the remainder.

Each connected one-to-three-lot set includes the ranked corner. The governing fit uses the retained footprint centroid, cached GHCN USS stations within 60 km, n ≥ 6 and r² ≥ 0.4. The screen uses only cached USGS 1/3 arc-second elevation with the unchanged S2-P halo and no regional mask or bottom cutoff. The estimated return must reach 150 m at P90 with 50 m of upper terrain before native review. The map links show retained-footprint centroids. Travel distances are straight-line kilometres.

The disk log covers 172 metadata requests and seven public-boundary requests, with 24,118,213 response bytes read. No elevation data was downloaded. The lane removed 20,242,432 allocated scratch bytes. Shared grids stayed read-only.

## Offline verification

With the SnowRecon GIS environment and Playwright, from the repository root run

```sh
export PYTHONPATH=scripts:data/gate76d
python -c 'import snowrecon_corners118 as m; m.render()'
python -m pytest -q tests/test_corners118.py tests/test_dossier_privacy.py
node tests/corners118_browser.cjs
```
