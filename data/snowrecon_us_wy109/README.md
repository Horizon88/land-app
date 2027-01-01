# Wyoming radius sensitivity and US search coverage

[Phone cards](../../docs/snowrecon_us/wy109/index.html) · [All 259 rows and the earlier single](radius.json) · [Coverage table](coverage.md) · [Gap checks](margins.json)

## R0-radius-diagnostic (62 km) — not R0 — not a pass

All 259 released layouts and the separately reported 41171510003300 remain **floor_near_miss**. The required 60 km search still finds five qualifying records at r² 0.9895205550133657 and supplies no floor.

Exactly 62 km includes station 506 for 257 of the 259 and the earlier single. For 41171510003100 it takes 62.00969767716871 km and for 41171520003000 it takes 62.02696297551882 km. Their strict 62 km fits stay at five with no floor. The comparison includes the sixth record at each exact distance where needed. It gives n = 6, r² 0.6209627270633606 and a diagnostic crossing of 1847.9681680730362 m. The high sixth station has fewer snow days than the lower 314 and 689 stations, weakening the elevation fit.

| Native layout | Return (m) | Vertical above six-station crossing (m) |
|---|---:|---:|
| 41171510003300 | 159.459716796875 | 351.0374755859375 |
| 41171520003000 | 109.418701171875 | 274.88916015625 |
| 41171510003100 | 95.8763427734375 | 409.6949462890625 |
| 41171510003100 + 41171520003600 | 95.8763427734375 | 409.6949462890625 |

Reused [#681 native measurements and dossiers](../../docs/snowrecon_us/near-miss-wy/summary.json) and [SNODAS context](../snowrecon_us_wy107/snow.json). The shared vertical calculation caps gain at full relief. Each prior vertical was positive, so lowering the crossing by the difference between 1903.8568145907702 and 1847.9681680730362 m adds that difference up to the cap. All four reach it. No changes to road, capacity, terrain, land checks, travel, tiers or scores.

| Station | GHCN | Elevation (m) | Mean days ≥50 cm | Complete seasons ending |
|---|---|---:|---:|---|
| 1082 WY | USS0010F30S | 2822.4 | 230.9 | 2009, 2012, 2013, 2016, 2018, 2019, 2021, 2022, 2024, 2026 |
| 314 WY | USS0010F02S | 2142.7 | 147.4 | 2015–2020, 2022, 2024–2026 |
| 497 WY | USS0010F29S | 2063.5 | 136.5 | 2017–2026 |
| 689 WY | USS0010F23S | 2499.4 | 183.5 | 2016–2021, 2023–2026 |
| 695 ID | USS0011F02S | 2048.3 | 126.6 | 2016–2021, 2023–2026 |
| **506 WY** | **USS0010F19S** | **2667.0** | **144.9** | **2016–2018, 2020–2026** |

## Coverage conclusion

The 50 regional rows cover nine in-scope states across five methods. Colorado is outside scope. Kenai and Gem remain unresolved and are excluded from this conclusion. No reviewed range combined an evidenced five-station corner, open parcel geometry and no prior search. No new gap run or lidar acquisition. This conclusion is limited to the published inventories through #684. Missing cells and absent records are unresolved. Early mask-only results do not establish a negative.

- Oregon and Washington have 8,875 five-or-more station observations in the #676 corner ledger. Coos and Curry lack verified geometry. Eastern Oregon's 1,103 earlier qualifying observations include the original five-county inventory. The 558 later window checks are separate.
- Nevada’s 58 retained Elko corners already had a forest search. Wyoming’s 42 forest contacts include 32 documented five-or-more fits. Montana's 5,456 unevaluated blocks remain inside an existing inventory.
- Idaho's northern and southeast strip records are counted by county. Gem and Butte have no usable complete service and Lemhi has only partial coverage. Open Idaho and Washington lidar queues belong to UsaC. Gallatin rank 96 stays with UsaB and the Utah and Ruby follow-ups stay with UsaD.
- The gap ledger contains overlapping geographic and work-queue observations. A null count means no count established. A zero counts qualifying records in that source only. The audit cannot rule out land absent from all inventories.

## Offline verification

Run with the shared GIS environment and `PYTHONPATH=scripts:data/gate76d`. The southeast inventory comes from merged #672 at 9c33bd77f. Run `python scripts/snowrecon_wy109.py` and `node tests/wy109_browser.cjs`. The focused suite includes tests/test_wy109.py, the #681 and #674 regressions, the pinned overlap fixture, search gate controls and private traversal. Both S2 modes replayed via data/s2p90/calibrate90.py. No network data downloads, no retained scratch grids. Free disk was 24 GiB at start and 23 GiB during checks.
