# Nevada terrain and snow diagnostics

This screen covers the R0-unqualified Nevada grid cells from #233 that intersect
the six requested #162 range windows. It uses the full Nevada portion of each
cell. Four cells touch two ranges. The fit table lists both, but the overall
counts deduplicate cells. Each routed group is assigned once, by its centroid's
cell and then the nearest intersecting range window, breaking ties by distance
to the window centre. Range labels describe screening windows, not surveyed
ridge boundaries.

## Result

The active R0 screen adds **zero passes and zero discretion sites**.
Of 2,953 county/APN records, 1,789 survived exclusions. Seventeen lacked
a grid centre and one lacked complete DEM coverage. Of 881 routed rows,
275 met all terrain gates across four distinct sites. The Nevada deck
adds 274 unverified cards in lot-count order. The East Humboldt pair
7530015 + 7540010 already has an unverified card and is counted once.

| Range | Cells | Routed | Terrain rows | Sites | Longest nonsteep return (m) | R2 cells | R2 passes / sites |
|---|---:|---:|---:|---:|---:|---:|---:|
| Toiyabe | 8 | 6 | 0 | 0 | 33.99143720824668 | 0 | 0 / 0 |
| Toquima | 4 | 0 | 0 | 0 | — | 0 | 0 / 0 |
| Monitor | 4 | 53 | 0 | 0 | 79.2088548662116 | 0 | 0 / 0 |
| Santa Rosa | 4 | 7 | 0 | 0 | 147.96623081975667 | 1 | 0 / 0 |
| East Humboldt | 3 | 132 | 23 | 3 | 282.97639104111704 | 1 | 2 / 1 |
| Jarbidge | 1 | 683 | 252 | 1 | 156.24497400571408 | 0 | 0 / 0 |

Only 17 terrain-ready rows have an R2 fit. Fifteen fail on supported
vertical. Elko lot 8090013 and the two-lot alternative 7530023 + 8090013
both clear the shadow gates with 169.1389830242456 m above the R2 floor.
They share one site. The other 258 terrain-ready rows have no R2 fit.
The Jarbidge rows are overlapping options at one site.

## Reading the evidence

1. [Relief and roads](relief.json) records 10 m pixel counts, USGS 3DEP tile
   hashes and TIGER 2025 road inputs. Both elevation extrema in the 201 × 201
   moving window must be within 1 km of a road. Only road-near pixels with
   at least 150 m local relief, outside non-private PAD-US 4.0 fee polygons
   and TIGER AIANNH, enter the query mask.
2. [Sources](sources.json) records the request fields and per-cell feature
   counts. Cells 231 and 342 returned 770 and 126 features on both ID and direct
   geometry searches against reported counts of 771 and 127 respectively.
   The screen uses the retrieved geometries only. Counts across cells
   can include the same parcel more than once.
3. [Decision table and measured rows](../snowrecon_us_nv_shadow.json) uses
   county and APN to deduplicate. It excludes ambiguous records, invalid and
   multipart shapes, public overlaps and tribal intersections. Absence from
   these exclusions does not establish title. The search follows contiguous
   shared edges, up to five lots by high point or eight by return direction.
   It is a directed search, not an enumeration of all connected subsets.
   Sites are connected components of rows sharing any county and APN.
   A null maximum means no nonsteep return was measured.

The active grade uses the shared R0 rules. A terrain-ready row must pass
raw vertical, return, sustained steepness, road and snowcat gates outright.
No shortfall qualifies for display. Snow floor and capacity remain unknown.
R1 uses a same-side proxy through the centres of the range windows because
there is no configured Nevada crest. R2 adds cooperative stations to R0
at the grid centre. Both are diagnostics. Only terrain-ready rows with
an R2 fit receive a separate shadow evaluation including capacity.

## Rebuild

Use a fresh scratch directory with the existing SnowRecon US cache of
station data, TIGER county and AIANNH files and the pinned Nevada PAD-US
archive. The builder tries cached 3DEP tiles first, then one staged USGS
tile at a time, then ImageServer for gaps. It stops below 5 GiB free.

```sh
export NV_SHADOW_WORK="$(mktemp -d)"
python scripts/snowrecon_nv_shadow.py fits terrain masks acquire publish
```

No accepted AWDB refit was present at build time. Once the refit is accepted,
rebuild from the new partition before combining the lanes. Newly qualified
R0 cells belong exclusively to the refit lane.
