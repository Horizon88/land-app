# Sweet Grass alternatives and remaining Montana gaps

[Phone cards](../../docs/snowrecon_us/site87/index.html) · [Site and lot ledger](../../docs/snowrecon_us/site87/sites.json) · [Operating checks and listing dates](../../docs/snowrecon_us/site87/sources.json)

## Two internally consistent groups

Both #609 reviews reflect unresolved resort or club affiliation. Edmund's manual property cards and the mapped-distance question remain open. Neither alternative is a new lead. The cadastral comparison uses #609's normalized recorded entity in memory. Anonymous group numbers apply within this dossier only. Mailing comparisons are separate Rule 10 checks. They do not determine the recorded group. No benchmark status changed.

* MT-D073EF65B4E27C0F belongs to the benchmark Base group. The full return polyline equals Base + East's, with 442.446533203125 m return and 417.22528894062407 m supported vertical. The southern arrangement offers fewer capacity days and a longer road gap. Lot 40111720401010000 is **built on and high assessed value**. An authorized MLRS oil and gas lease overlaps 1,291,590.6881104112 m² there and 4.360813210080927 m² on South. The latter is a mapped sliver requiring title verification. The combined lease share is 16.650638021382705%. The largest mapped easement layer is a PAD-US edge overlap of 0.052268012820619755%.
* MT-3BF072B87B898771 has one recorded ranch entity across its three lots, separate from Base. Lot 49111613101010000 therefore remains a different-group neighbour of the benchmark. Return is 237.67529296875 m and supported vertical is 233.92450769062407 m. The 12.911436889717168 m parcel road gap masks a 2,755.5121644356855 m base gap. No mapped authorized lease or easement overlap in the queried layers.

The benchmark and Base + East cite #404 and #453. Both alternatives reuse #609's verified lidar, complete contact ledger, footprint fits, per-source boundary results and route measurements. Both routes avoid sustained steep ground. Exposure is a terrain indicator. Lease and mineral rights are separate from surface boundaries. Shares use EPSG 5070 areas of the cadastral lots. Federal mineral classes follow the #397 method. See the ledger for unrounded results and PLSS joins.

The Section 8 exchange patent is cited from #404. Neither the MLRS acquisitions layer nor the historical Forest Service archive settles current deed restrictions. Patent evidence outside #404 remains unknown. The county and MDT chain is a benchmark reference only. Winter service and legal connections for both alternatives are unknown. On 2027-01-01 the four repository listing files contained 51,541 US records and no qualifying point within 250 m. Sale status remains unknown. Only the four additional lots received fresh IRS and operating parcel checks, with 67 operating parcels checked. The manual review remains controlling.

## Coverage and supervisor comparison

[Grid evidence](../../docs/snowrecon_us/site87/gaps.json) · [FSE-19 comparison](../../docs/snowrecon_us/site87/recovery.json) · [Eastern window fits](../../docs/snowrecon_us/site87/east.json)

* Ten attempts represent nine distinct lot sets. MT-1F7456D9284327B0 occurs on two grids. Missing cells per grid are 1,343,195, 496,108, 335,722 and 3,243,830. The last count is shared by seven attempts. TNM shows only the previous Phase 5 DEM. The alternate surveys lack two verified controls. All ten remain pending. The n50w111 product returned HTTP 404 on 2027-01-01. All 15 TNM results were adjacent products. Twelve windows remain pending.
* The four-lot FSE-19 layout loses 66.8718099808468 m of supported vertical and misses by 10.793984603138597 m. The nine connected additions use the existing 3 m analysis grid from 1 m source data. For each five-lot set, recompute the station fit and shift the archived supported vertical by old floor minus own floor, bounded by relief. Five recover the vertical threshold, three remain short and one has only five stations. Adding 25059905101010000 gains terrain. The other four recoveries come from changing the station set. This is a comparison only. All other diligence and native gates remain required before promotion.
* Of #609's 1,100 remaining Other MT windows, 16 already had complete residual scans and 12 are the missing border tile. For the remaining 1,072, take the highest valid USGS 1 arc-second cell centre inside each 12 km core across all contributing tiles. Use the cached 60 km SNTL fit. Station counts were zero for 1,035, one for 19, two for one and three for six. For the other 11, the prior 1/3 arc-second upper bound already precludes any S2 corridor. No new corridor or lidar work was warranted.

## Reproduction

Use the #609 public inputs and station cache. Run each stage in order. The [run ledger](../../docs/snowrecon_us/site87/runs.json) records byte reservations and free disk. Only this lane's scratch under `.west/site87` is disposable.

```sh
python scripts/snowrecon_site87.py acquire dossier diligence gaps recovery east stats
python -m pytest -q tests/test_{site87,review84,audit82,search_gate2,id74,id79,id80}.py data/gate76d/test_module.py
NODE_PATH=.west/node_modules node tests/site87_browser.cjs
```
