# County road and winter access review

[Open Gallatin in Plot Swipe](../../index.html?plot=FSE-12-MT-E0EBF246D0D6F66C#snowrecon-fs-edge) · [County sources, URLs, HTTP outcomes and exact site membership](sources.json)

This review covers 106 layouts in the 13 requested counties on 30 December 2026. Two layouts cross Gallatin and Park and appear in both county inquiries. These are layout counts, not independent routes. Sweet Grass is excluded. No terrain tier, claim, travel record, listing or title conclusion changed.

**No approach has verified public travel rights throughout.** An authorized case intersects 62 routes. Its mapped area cannot establish alignment or third-party permission. The other 44 lack evidence of a continuous public route. Winter service is unknown end to end on 105 approaches. The Monte Cristo approach includes a seasonal closure on SR-39. Of 878 segments, 92 have published plow assignments, 785 are unknown and one has a seasonal closure. A service assignment cannot guarantee current conditions.

## County sources

Each county link opens its single unsent draft. The inventory link opens that county’s Census road file. The source table also covers the state DOT, county or statewide road layer, USFS motor vehicle map and forest alerts, BLM public and limited motorized roads, authorizations and acquisitions. A successful service response establishes availability only. The USFS motor vehicle service timed out and alerts returned HTTP 403. Those restrictions remain unknown.

| County | Layouts | Segments | Road network | Winter publication and limits |
|---|---:|---:|---|---|
| [Missoula, MT](../../snowrecon_records_requests/missoula_roads.md) | 1 | 3 | [TIGER](https://www2.census.gov/geo/tiger/TIGER2025/ROADS/tl_2025_30063_roads.zip) | [Source](https://www.missoulacounty.gov/government/public-works/road-division/) · Unknown. HTTP 403 |
| [Meagher, MT](../../snowrecon_records_requests/meagher_roads.md) | 10 | 102 | [TIGER](https://www2.census.gov/geo/tiger/TIGER2025/ROADS/tl_2025_30059_roads.zip) | [Source](https://www.meaghercounty.net/) · Unknown. HTTP 406 |
| [Broadwater, MT](../../snowrecon_records_requests/broadwater_roads.md) | 31 | 219 | [TIGER](https://www2.census.gov/geo/tiger/TIGER2025/ROADS/tl_2025_30007_roads.zip) | [Source](https://www.broadwatercountymt.gov/) · Unknown. HTTP 403 |
| [Gallatin, MT](../../snowrecon_records_requests/gallatin_roads.md) | 17 | 178 | [TIGER](https://www2.census.gov/geo/tiger/TIGER2025/ROADS/tl_2025_30031_roads.zip) | [Source](https://www.gallatinmt.gov/road-bridge) · Unknown. HTTP 404 |
| [Park, MT](../../snowrecon_records_requests/park_roads.md) | 23 | 162 | [TIGER](https://www2.census.gov/geo/tiger/TIGER2025/ROADS/tl_2025_30067_roads.zip) | [Source](https://www.parkcountymt.gov/Government-Departments/Roads-Bridges/) · County directs snow removal and scheduling inquiries to the shop. No route schedule verified. |
| [Bonner, ID](../../snowrecon_records_requests/bonner_roads.md) | 3 | 10 | [TIGER](https://www2.census.gov/geo/tiger/TIGER2025/ROADS/tl_2025_16017_roads.zip) | [Source](https://www.bonnercountyid.gov/roads) · Unknown. SSLError |
| [Boundary, ID](../../snowrecon_records_requests/boundary_roads.md) | 2 | 21 | [TIGER](https://www2.census.gov/geo/tiger/TIGER2025/ROADS/tl_2025_16021_roads.zip) | [Source](https://boundarycountyid.org/departments/road-bridge/road-bridge-winter-operations/) · Seven maintenance areas. Only assigned segments credited. |
| [Shoshone, ID](../../snowrecon_records_requests/shoshone_roads.md) | 4 | 83 | [TIGER](https://www2.census.gov/geo/tiger/TIGER2025/ROADS/tl_2025_16079_roads.zip) | [Source](https://shoshonecounty.id.gov/public-works/) · Four-inch trigger on plowed roads. Moon Pass closes for winter and Thompson Pass service ends after Thanksgiving. No alignment to those gates verified. |
| [Benewah, ID](../../snowrecon_records_requests/benewah_roads.md) | 1 | 30 | [TIGER](https://www2.census.gov/geo/tiger/TIGER2025/ROADS/tl_2025_16009_roads.zip) | [Source](https://benewahcountyid.gov/wp-json/wp/v2/pages?slug=public-works&_fields=content) · Three road districts. No plow schedule verified. |
| [Elko, NV](../../snowrecon_records_requests/elko_roads.md) | 3 | 11 | [TIGER](https://www2.census.gov/geo/tiger/TIGER2025/ROADS/tl_2025_32007_roads.zip) | [Source](https://www.elkocountynv.net/departments/roads/index.php) · Unknown. HTTP 403 |
| [Rich, UT](../../snowrecon_records_requests/rich_roads.md) | 2 | 21 | [TIGER](https://www2.census.gov/geo/tiger/TIGER2025/ROADS/tl_2025_49033_roads.zip) | [Source](https://www.richcounty.gov/road-department/) · Winter snow removal is mentioned without route priorities. |
| [Cache, UT](../../snowrecon_records_requests/cache_roads.md) | 5 | 23 | [TIGER](https://www2.census.gov/geo/tiger/TIGER2025/ROADS/tl_2025_49005_roads.zip) | [Source](https://www.cachecounty.gov/road/gate-closures.html) · Seasonal restrictions and conditional closure exhibits. Approach gate locations require confirmation. |
| [Morgan, UT](../../snowrecon_records_requests/morgan_roads.md) | 6 | 39 | [TIGER](https://www2.census.gov/geo/tiger/TIGER2025/ROADS/tl_2025_49029_roads.zip) | [Source](https://www.morgancountyutah.gov/) · Unknown. HTTP 403 |

## Reading the evidence

The review reuses 36 exact approaches from the earlier access work and adds 70 from the matching layout footprints. It follows connected TIGER vertices from the parcel boundary toward a mapped winter route or highway. The graph search uses 15, 30 and 50 km search buffers as needed. A separate off-network segment preserves any gap. The first road edge at the destination distinguishes reaching a junction from travelling on the route. This is neither driving guidance nor a winter time estimate.

Each [diligence record](../../../data/snowrecon_us_due_diligence/) is keyed by site ID, with an access-only sibling ending in `.access.json` when there is no primary record. In `winter_road_evidence`, path indices and fractions locate each split on the original line. Each section retains length, jurisdiction, travel status, service status and outstanding questions. The two source dictionaries record the exact queries and the county references point to the table above. A road overlay requires at least 60 m along a 12 m band. Crossings, mapped maintenance, federal management and inventory matches alone confer no right to travel. The weakest section controls winter status. One unresolved link prevents through access. The grant flag prioritizes obtaining the instrument even if another section also lacks evidence.

No inquiry was sent. The drafts omit resolved sections. Their cumulative distances are rounded for reading. The evidence files retain full precision. Confirm public acceptance, reciprocal use, plow limits and applicable gates with the responsible offices before relying on any route.

To reproduce, fetch the two source revisions listed in the table JSON and use the repository GIS environment and shared PAD-US and TIGER caches. Run `python scripts/snowrecon_county_roads.py /path/to/empty-external-scratch`. The builder uses public GET requests, checks free space and does not send drafts. Live services may change. No terrain download is required.
