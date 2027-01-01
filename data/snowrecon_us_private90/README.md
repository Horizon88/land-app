# Private returns in Wyoming and eastern Oregon

[Phone review](../../docs/snowrecon_us/private90/index.html) · [Range counts](../../docs/snowrecon_us/private90/summary.json) · [Private parcel coverage](../snowrecon_us_union90/README.md) · [Five-station review](../../docs/snowrecon_us/coverage88/index.html#review)

## Findings

No new layout passed. In the Absarokas, 16490302813000 returned 196.306396484375 m with 366.3297989674961 m above its floor and a 0 m road gap. The uphill route failed and 2.262023618648737 days fell 0.737976381351263 days short. The other five [Wyoming layouts](WY-terrain.json) missed both return and capacity. Adding 36192530023100 to 36192530013500 reduced road distance from 39.88214875417527 to 14.222223326513513 m but left the 47.12646484375 m return unchanged. No layout missed a single gate within discretion.

Of 606 private paths verified against county polygons, 597 had distinct endpoints within their range. We checked 240 endpoints against parcel records. These counts describe the covered geometries only. A zero can reflect missing private geometry or the scheduling boundaries.

| Range | Previous returns | Private endpoints | Checked | New 1 m layouts | Cited 1 m layouts |
|---|---:|---:|---:|---:|---:|
| Bighorns | 568 | 0 | 0 | 0 | 0 |
| Wind Rivers | 3,041 | 0 | 0 | 0 | 0 |
| Absarokas | 20,806 | 46 | 40 | 1 | 0 |
| Snowy Range | 1,014 | 128 | 40 | 0 | 0 |
| Wyoming and Salt River | 4,726 | 53 | 40 | 4 | 0 |
| Tetons and Gros Ventre | 605 | 40 | 40 | 1 | 0 |
| Wallowas | 4,319 | 90 | 40 | 0 | 0 |
| Elkhorns | 4,564 | 240 | 40 | 0 | 3 |
| Blue Mountains | 81 | 0 | 0 | 0 | 0 |

[Wyoming](wy-land.json) had parcel contacts for 141 of 160 routes. The other 19 lacked an eligible contact. Of 30 layouts, four required boundary review, ten had ambiguous parcel identities, five had only five stations, four lacked a qualifying floor and one was excluded as operating land. Six advanced to native terrain, including the same single lot with and without its adjoining lot. The affiliation check found no complete entity and mailing match for those six lots. One operating-area lookup failed and some records were incomplete. Official clearance remains unknown.

[Oregon](or-land.json) had 80 contacts and 53 layouts. Thirty have unresolved edges, 17 have five stations, three lack a qualifying floor and three exactly match #623. The Baker layouts returned 88.6109619140625, 52.0147705078125 and 92.4476318359375 m. The [current list](../../docs/snowrecon_us/private90/summary.json) and the earlier 16 five-station records overlap. Neither list supplies candidates.

## What was searched

The #624 S2-P extension is pinned to 655ec33849ea1c237daa8809c966a32b137eccda. The shared calibration reproduced both modes and all 70 reference hashes. Sweet Grass retained the three lots together at a 2236.420707153126 m floor, 482.558837890625 m native return and 804.4054647218741 m vertical with steep review. Yellowstone Club remains excluded.

The 29 #625 county hashes were checked against the actual geometries. Trust is a possible Wyoming neighbour only. Parcel gaps are outside the search. Harney remains at two stations. None of these maps establishes private title.

We scheduled the S1 hint and halo on the 12 km grid and retained the conservative upper-terrain exclusions from #623. The 1,108 Wyoming and 331 eastern Oregon cores use a 3 km apron on a 10 m grid from USGS 1/3 arc-second data. Of the Wyoming cores, 468 reused upper bounds and 640 were read again. The hint schedules whole cores. Neither a snow mask nor a bottom-height filter clips a route.

Wyoming groups use the closest GNIS range point to the origin core center, adding Teton and Gros Ventre to #595. Oregon uses the #587 first-matching county group at the terminal. Union goes to Wallowas, Grant to Elkhorns and Umatilla to Blue Mountains. These are scheduling groups with different coverage from earlier searches. #591’s comparison is the 605 Teton paths, separate from its 527 inholding checks. The earlier Wyoming #568 top 40 were entirely on mapped public land. #587 checked 40 per Oregon range.

## How to audit a route

1. The existing unrestricted D8 graph supplies an upper bound. Removing public edges cannot increase maximum reachable drop or create an uphill rise. We reuse complete prior Wyoming windows with no possible starts. For other windows we require the p90 drop bound, then check possible private origins with the unchanged 500 m uphill test on the full raster. The nearest qualifying node gives only a provisional floor. A continuous 25–45° rise must reach 50 m and the peak must reach floor plus 150 m.
2. A path descending at least 15° cannot extend farther than unrestricted drop divided by tan(15°). We round that bound outward, add four grid cells and hash the covered parcel union in that rectangle. The shared extension traverses the exact private graph with the original terrain raster. Every retained polyline is independently checked against the original county unions. The S3 computation can be done before traversal because it depends on the origin and unmasked DEM only.
3. The compressed ledgers store row-major 1800 × 1800 cell indices. The ID contains the core key, origin index and terminal index. Use the #595 route transform. Sort by drop times 0.7617123451188657, retain one per distinct endpoint within each range, and examine up to 40. The keep threshold uses 0.9306833983331612. Reported drops are terrain proxies. Only native evidence supports a terrain decision.
4. Earlier terminal matches are citations, not proof that two paths start or travel together. Parcel intersections and same-record neighbours determine the actual footprint. Reused lot evidence is cited before native selection. The queue favours the ranked anchor, one to three lots and both single and combined alternatives. Each source must independently meet the 5 m rule and an eligible edge must be demonstrated. Unknown owners cannot join blocks by mailing similarity.

## Existing reviews

The earlier ledgers are #549 and #554 for forest edges and layout proxies, #568 and #591 for Wyoming contacts, #587 for Oregon, #595 and #603 for interior Wyoming and Carbon, #615 for easement and floor review, and #623 for additional coverage. The single Carbon lot stays in the manual instrument batch with public access closed under the 1998 easement. All 16 five-station footprints remain near misses. No alternate snow model was applied.

## Replay

Use the existing GIS environment, #625 local unions, #595 GNIS and window caches, #587 Oregon grids and the unchanged terrain engine built from scripts/snowrecon_gate74.cpp. Run from the repository root with scripts and data/gate76d on PYTHONPATH. Acquisition stops below 6 GiB. The disk ledger includes interrupted and repeated transfers. The first Wyoming batch includes overlapping header and range reads from startup. Its logged total is below 2 GiB. The [transfer log](disk.json) totals 10,075,207,017 bytes across runs. The largest logged batch was 880,955,541 bytes. Minimum free space immediately before acquisition was 6,732,185,600 bytes. The log includes a second fetch of two Absaroka tiles after the initial road lookup lacked the 2025 Census TIGER Park County file. Shared tiles are read only.

```sh
mkdir -p /tmp/sr90b
python data/s2p90/calibrate90.py > /tmp/sr90b/cal
python scripts/snowrecon_private90.py plan
python scripts/snowrecon_private90.py resume
python scripts/snowrecon_private90.py rank EOR
python scripts/snowrecon_private90.py rank WY
python scripts/snowrecon_private90.py land OR
python scripts/snowrecon_private90.py land WY
python scripts/snowrecon_private90.py select
python scripts/snowrecon_private90.py measure
python scripts/snowrecon_private90.py references
python scripts/snowrecon_private90.py report
```
