# Utah lidar retries

All 100 Utah footprint and R0 floor combinations from #435 are measured. The original ledger goes from 130 outstanding to 30. Those 30 Elko comparisons were measured separately as exact repeats in #436 (ba90998453acf7dbf787cf3d04aa3e8459677bc8), leaving zero outstanding across the two efforts.

| Parent | Retries | Terrain pass | Steep review | Fail | Eligible comparison |
|---|---:|---:|---:|---:|---|
| Summit PP-59 | 17 | 15 | 0 | 2 | Parent touches at a point only. Gap and shared edge both 0 m. Four disconnected layouts remain excluded. |
| Morgan 0958 | 27 | 5 | 1 | 21 | No better verified option. Parent return 185.34130859375 m. |
| Cache 17-009-0003 | 9 | 0 | 9 | 0 | Retain 17-010-0006 with 181.9912109375 m return, equal to the parent. |
| Weber 230070021 | 10 | 10 | 0 | 0 | Retain 230070023 with 158.39599609375 m return against the parent's 180.8717041015625 m. |
| Summit PP-61 | 37 | 19 | 0 | 18 | No better verified option. Parent return 167.448486328125 m. |

No discretion cases. The two singles fail independently. PP-61 has 137.3375282268821 m above floor and PP-65-A has 139.236572265625 m return. The other 98 are contiguity comparisons only. The source supports no common-ownership conclusion. No new lead, claim or tier change. The eight options in handoff.json are identical to #435. Alternative ownership, deed limits, easements, winter access, sale, improvements, assessed value and resort or club status remain unknown. Every comparison includes the seven #430 travel distances.

## Evidence

Use scripts/snowrecon_ut_pending_100.py with stages start, fetch, retry, parity, compute and publish in that order in a clean .west/ut41 scratch directory. The four county runs reserve bytes independently under 2 GiB each, including the Morgan control and retried requests. The Cache meter includes two interrupted metadata attempts before isolating the HTTP meter in its own process. sources.json records free disk in bytes, sources, subwindows and grid hashes.

Use #430's complete adjoining-lot and public-strip decisions and #435's exact pending keys. Reacquire parcel IDs and geometry only. Read USGS 1 m windows around the combined footprints with 500 m of margin. Use the first valid elevation on the snapped 3 m analysis lattice, filling only missing cells from further projects, including windowed tiled TIFFs. No 0.5 m fallback. Each footprint requires finite elevations through its 5 m buffer. The Morgan control independently reproduces #435 with the original window. Keep both mapped route checks and sustained steep warnings. Steep area higher than the return is an exposure indicator, not an avalanche assessment.

The Base + East label ranks the new comparisons within each parent independently of eligibility. Prefer a higher maximum on the upper lot, a greater share above 35° there, a mapped return segment on the gentler lot and a route to a road within the union. Break ties by base road distance, longer return on the base, fewer lots and stable IDs. The label never affects gates or the handoff.
