# Utah · Morgan recovery and native terrain checks

[Phone cards](../../docs/snowrecon_us/ut88/index.html) · [Review ledger](review.json) · [Disk checks](disk.json) · [Prior comparison](../ut85/compare.json.gz)

## Morgan remains ownership_unverified

The two #612 layouts retain their 196.0751953125 m return. The historical 25-station floor was 2218.84071676597 m (r² 0.6852961344263865). Both footprint fits use 23 stations and give 2260.161513643619 m (r² 0.7296592257653692). Station lists are in the ledger. This reduces supported vertical from 183.07529885903023 to 141.75450198138105 m, short by 8.24549801861895 m.

UGRC yielded 20 contact observations across three lots. The [previous assessor check](../ut71/README.md) returned HTTP 403 at www.morgancountyutah.gov. Geometry cannot prove common ownership. No recovery claimed. One useful comparison from the pinned ledger is 00-0000-2111 + 00-0000-2129 + 00-0000-2426. The added lot shares 1657.041406597402 m with 2111. The historical measurement keeps the same return, with a 2553.65966796875 m high point and 307.9347663248086 m above its own 2245.7249016439414 m floor. This is prior evidence only. Rule 10 remains unknown.

## Earlier batch

All 27 pending Cache layouts failed on native 1 m measurements. Six meet the return threshold but reach at most 2.5856339898587533 days of capacity. Summit (assessor HTTP 404) and Grand (no comparable source) remain on the manual list.

The 2018 and 2020 Weber grids lacked 148935 and 192778 required centres. The USGS 2013 Wasatch Fault 1 m window covers both completely. Its native spacing is 1.0000000000002733 × 1.0000000099882764 m. The earlier exact equality filter skipped it. Check the native EPSG 26912 window twice, retaining the affine transform and pixel digest. No interpolation. The existing exposure helper uses nominal integer metre bounds in zone 12. The single and pair have 34.345947265625 and 79.3035888671875 m returns and zero vertical above their floors. No LAZ or 50 cm substitutions.

## Four more groups

| Group | Fresh corridors | Off public | Replaced prior hits | Fresh parcels including mixed traces | Layouts |
|---|---:|---:|---:|---:|---:|
| Wasatch / Bear River | 40 | 6 | 9 | 13 | 34 |
| Uintas | 40 | 2 | 3 | 6 | 6 |
| Wasatch Plateau / Tushars / Markagunt-Aquarius | 40 | 1 | 3 | 1 | 1 |
| La Sal / Abajo | 40 | 0 | 0 | 0 | 0 |

Seven connected Cache additions bring the inventory to 27 lots and 221 neighbour observations. Retain all 41 layouts. Nineteen are excluded by Rule 10, including seven disconnected options whose earlier reasons remain in the ledger. Five await ownership verification. Two Summit fits miss r² 0.4 at 0.3969292035945447 and 0.39790288109729294. Garfield's PAD-US overlap is 6.360762785500286 m wide. Four combinations await lidar beyond the 15-layout batch. No qualifying high public-land corner within 5 m.

Of the 15 measured, seven fail and five are excluded. Three connected Cache options warrant steep review only. All include 16-017-0004 and retain 180.55712890625 m returns. Adding 16-015-0005 yields 3.0986394716291374 days, adding 16-017-0002 yields 3.01106314022321 and adding both yields 4.090895358878852. The cat and return paths avoid sustained steep terrain. Cards show steep share, longest section, avalanche exposure, seven distances in km and building, value (at least $1 million) and plat flags. Verify ownership control, title, easements, exchanges, winter rights and current sale evidence before reporting. Affiliation remains unresolved.

Rule 10 uses the #612 comparison against 82 controls, the Cache reference, entity and development terms, 13283 IRS Utah records and plat signals. Seven fresh lots intersect mapped operating areas and operating runs. Five more match both entity and full mailing tuple of run parcels in memory. For example 16-007-0002 matches 16-007-0001 with 753.4713481837597 m of runs. All affected combinations sort last regardless of terrain. Absence from the map cannot clear land.

## Replay

Use the [prior environment](../ut85/README.md) with data/ut88 appended to PYTHONPATH. Run batch88, sources88, next88, contacts88, extend88, measure88, operating88 and publish88 in order from the repository root. Use fresh private scratch in .west/ut88. The disk log records the outer meter and immediate request checks in KiB. There were 1207 requests, 402187967 bytes and a minimum 6670036992 bytes free. Stop acquisition below 6 GiB. Preserve shared tiles.

Offline checks use pytest on data/ut88 plus the prior suite, node tests/ut88_browser.cjs and cached data/gate76d/calibrate.py. No module, ranking, tier or claim changes.
