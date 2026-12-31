# Montana forest-edge lidar recheck, 30 December 2026

[Open Teton in Plot Swipe](../../../index.html?plot=FSE-60-MT-27CD865558395516#snowrecon-fs-edge). No site gained 1 m confirmation. Jefferson and Powell now await lidar. Routes, access distances and claims are unchanged.

| County and card prefix | 1 m products in buffered search | Private cells with elevations / required private cells | Decision |
|---|---:|---:|---|
| Jefferson FSE-28 | 0 | — | Pending lidar (no 1 m coverage) |
| Powell FSE-32 | 0 | — | Pending lidar (no 1 m coverage) |
| Deer Lodge FSE-30 | 2 | 0 / 200,787 | Both tile windows lack elevations inside the parcel |
| Teton FSE-60 | 1 | 483,950 / 1,094,537 | Partial coverage |
| Deer Lodge FSE-25 | 2 | 0 / 1,050,336 | Both tile extents fall outside the analysis window |

The last three sites stay pending. A product near a parcel precludes the empty-index exception under the original screen. Retry when USGS coverage expands. None of these three whole sites has enough data to remeasure vertical, descent, cat route, steep exposure or capacity. The two sites without indexed coverage still need independent checks of ownership class, exchanges, title restrictions, easements, winter access and sale status.

In Teton, lots 31348329101010000 and 31348330101010000 have complete private cell coverage. The existing two-lot evaluation FSE-60-MT-EF5FB86D24AB53F6 in the [layout ledger](../mt.ledger.json.gz) is 2325.8356109236147 m from a mapped road. It fails the 1 km gate. The five-lot assembly must be assessed as a unit.

Run `python scripts/snowrecon_fs_edge_mt_lidar.py` to refresh the [evidence](../../../../data/snowrecon_us_fs_edge_mt_lidar.json). The [USGS National Map](https://tnmaccess.nationalmap.gov/api/v1/products) queries use the shared 500 m buffered envelope for project DEMs and each footprint's bounding box for the seamless 1 m inventory. All five seamless searches returned zero products. The evidence includes query parameters, tile URLs and read-window digests. The replay uses metered range reads, the shared 3 m analysis grid and clipped private geometry. The required mask adds 5 m for gradients. Teton lacks 617,373 cells including that buffer. No missing heights were filled. A complete new surface requires a fresh shared route and capacity evaluation before publication.
