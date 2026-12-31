# Western Montana and Wyoming · partial coverage

No new lead. See [the phone report](index.html) for all 29 lidar layouts and [the full ledger](report.json) for holds and reserves. No change to claims, tiers or the shared decision module.

* The best return with an eligible snow floor was 125.76123046875 m on Flathead 07383325401010000. It missed return by 24.23876953125 m, vertical above floor by 51.66383561059797 m and capacity by 1.769339019793726 days.
* Flathead 07370203301010000 reached 145.01220703125 m in a terrain-only comparison, a 4.98779296875 m shortfall. Its five stations gave r² 0.7597720274533207. It needs a sixth station and a new footprint fit before evaluating vertical and capacity.
* Mineral 54285206201020000 overlaps the operating Lookout Pass polygon by 7205.674837021686 m². Excluded under Rule 10.

## Search limits

The compressed archive lists each of 43,962 scoped S2 paths from the #567 non-prior stream with rank, EPSG:5070 bottom, forest gap and scheduling reason. County comes from TIGER geometry. Mineral uses 54 in the cadastral records. Prior #567, #568 and #579 paths are cited through their archive IDs. Ravalli (#575) is outside this lane. Coverage omits public-bottom Montana paths and bottoms over 1 km from forest. These are scheduling limits. None are negative parcel decisions.

[MT](MT.json) gives exact contacts for 1,658 paths. Seeds contain the bottom or at least half the path and lie within 5 m of USFS fee land. Teton's 605 remaining paths had public bottoms and less than half their length outside mapped public land. Lincoln WY had no paths in this stream. [WY](WY.json) instead checks all 521 Teton and six Lincoln interior holes in the county-clipped PAD-US 4.0 USFS union, including slivers. Positive area and a forest gap ≤5 m were required. These are potential inholdings, ranked by intersection area. This method misses open edges. No new Lincoln WY anchor qualified.

After earlier ledger matches, 234 MT and 68 WY parcels received preliminary local fits. The first 20 per state by archive rank or hole overlap, with Montana county top-ups to three where available, plus remaining qualified and near-miss fits yielded 72 anchors. [Neighbour checks](neighbours.json) cover 108 polygons including two steps of same-record expansion. Keys are public source object IDs. Parcel IDs identify lots. A route contact marked anchor is provisional until the record's citation and status are checked. Ownership is an in-memory normalized record comparison. Point contact alone does not join parcels.

161 connected one-to-three-lot options include 88 held for PAD overlap or no private remainder, 11 disconnected after clipping, five boundary reviews, 27 reserves, one resort exclusion and 29 lidar checks. Width and depth up to 5 m are allowed on each public layer. Measurements use the largest continuous private component reaching every lot. Detached areas are recorded. At least one lot must reach forest on PAD-US and BLM SMA. Blocks were scheduled by best final footprint fit class then largest usable area in class. Ten blocks received native USGS 1 m checks including a 5 m buffer, pixel identity verification and the shared 3 m analysis grid. Highest forest contacts use native cells within 5 m of both forest layers. Each union has its own floor, descent, cat route, exposure and TIGER road distances. A road distance does not establish access rights. The 25 comparisons without floors cannot pass. SEARCH-GATE-2 M1 is enabled. The [Sweet Grass replay and Yellowstone Club exclusion](calibration.json) precede screening.

## Outstanding checks

The [run log](run.json) includes map and grid hashes, reference counts, layer URLs, transfer and disk evidence. Rule 10 compares operating OpenSkiMap geometry and names, name or mailing matches to possible operator records selected by a first brand token inside eight ski areas, and IRS exempt categories. Turner is point-only. These limited references cannot clear parent companies, developer ties, private clubs or built-out subdivisions. Name or address hints require review. A non-club exempt match alone does not exclude. Improvement and subdivision flags are unknown in WY. High value flags use a $1 million total-value threshold.

The [handoff](handoff.json) records unresolved items per measurement. Check title and exchange instruments, mapped easements and their terms, recorded road rights and county winter maintenance, and current listings before pursuit. Travel figures are straight-line kilometres to airstrip, public, airline and major airports and three population tiers. No registry inquiries were sent.

For a fresh live run use an empty SNOW_NEIGHBOUR_WORK directory, existing SnowRecon station, access, map and PAD-US caches, and run `python scripts/snowrecon_west79.py all`. Live source data may change. Run `python scripts/snowrecon_west79.py render` to rebuild the phone view offline.
