# Anchorage and Mat-Su lidar verification • 2 January 2027

**Pending (throttled).** At 07:00:04.534886 UTC the USGS LPC host returned
HTTP 429 with a 120 s retry interval on 63526771. The preceding #772 throttle
was at 06:15:43.100922 UTC. The run stopped immediately under the lane backup.
63536773 and 6VVP00456 were never requested. Zero tile bytes were received,
no control was fetched and cleanup found no temporary files. All four checks
on each tile are null (untested). No grid or terrain solver ran. Alaska remains
open and no site is a verified lead.

## Scope and order

The [#772 catalogue](../snowrecon_us_ak121/catalog.json) has twelve matched
LAZ and Original Product Resolution (OPR) products. Three contain an archived
centre. The other nine retain their exact bounds and reasons in that catalogue.
The northern Mat-Su centre has no tile in this selection.

The priority measure is the area of the archived layout in the private class.
It uses the borough ledgers for [Anchorage](../snowrecon_ak_blocks/anchorage/report.json)
and [Mat-Su](../snowrecon_ak_blocks/matsu/report.json). This is an acquisition
order only. Class and common ownership are separate.

| Tile | Archived site | Area (m²) | Snow fit |
|---|---|---:|---|
| 63526771 | Anchorage five lots, common ownership unconfirmed | 1,919,672.448 | 7 stations, r² 0.33872380773015465 |
| 63536773 | Anchorage same-group pair | 371,342.217 | 7 stations, r² 0.33872380773015465 |
| 6VVP00456 | Mat-Su single, separate Native corporation class | 162,607.665 | 0 stations |

The [AK64 neighbour and access review](../snowrecon_us_ak64/README.md) found
17 other neighbours of the Anchorage pair, none matching the group. Its earlier
native return was 153.159973 m with 1.421719 terrain-only days. Mat-Su grouping
remains provisional. No extension or borrowed floor. The previous
[lot 28 and Kenai results](../snowrecon_us_route122/README.md) stand.
Sweet Grass retains the mapped western alternate route and unresolved affiliation.

## Method

The #772 sample design places 14 points on the 3 m grid around each archived
centre in NAD83 UTM zone 6N. The #463 implementation uses only class 2 ground
within 1 m, inverse-square weighting and no extrapolation. Each point requires
ground support and nonempty comparisons in both checks. The first compares
the 1 m grid with the containing OPR cells over a ±10 m square excluding the
centre. The second recomputes heights at those native pixel centres inside the
same square. Any absolute difference over 0.5 m fails the check. These are two
comparisons to a separately published raster from the same survey. They do
not establish two independent survey acquisitions.

The [tile records](tiles.json) record the blocked checks and source URLs.
The [meter](disk.jsonl) logs UTC, free space, transfers and cleanup.
Run `python -m pytest -q tests/test_ak123.py` for offline checks.
The acquisition script is separate and uses only marked scratch.
The existing Alaska cards are covered by `node data/snowrecon_us_ak64/browser.cjs`.
No new card, route, ranking, photo, workflow or viewer registry change.

The plan flags a historical dossier audit failure on docs/snowrecon_b71_r16.html
and a Weber 117 alias issue. The focused registry test passed here. The global
dossier suite was outside this run. Neither registry was edited.
