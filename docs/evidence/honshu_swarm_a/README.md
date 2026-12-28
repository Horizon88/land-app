# Honshu resort parcel review · 28 December 2026

Open the [parcel map](../../snowrecon_honshu_swarm_a.html#HON-003) or inspect the [data](../../snowrecon_honshu_swarm_a.json). All 40 sites remain on registry hold. No plot qualifies for clearing or private ski-through on the evidence reviewed.

## Findings

The scan covers 36 published leads and four new search areas in 26 municipalities. Seventeen areas intersect numbered MOJ 2026 lots. The 874 overlapping and 479 shared-edge neighbours produce 40 potential bases and 15 variants with adjacent protection forest. These are alternative shapes and can reuse a lot. They convey no title, clearing permission or access rights.

| Site | First constraint or evidence gap |
| --- | --- |
| HON-003 · 由利本荘市 | 22-lot base, 157 cm snow normal, 35 m to a mapped road. DEM1A relief is 147 m against 150 m required. Connected intermediate vertical is 78 m and the fall-line result is 71 m. |
| HON-012 · 茅野市 | No numbered lot intersects. The area also fails the snow check at 30 cm. |
| HON-020 · 軽井沢町 | 116-lot base fails snow at 26 cm. Incomplete DEM1A coverage also precludes promotion. |
| HON-027 · 山ノ内町 | No intersecting numbered lot. The area passes snow at 148 cm, but has 115 m of sustained steep terrain. |
| HON-033 · 北秋田市 | Only 44% mapped. All four bases fail snow at 81–84 cm. |
| HON-002 · 湯沢町 | The 114-lot base passes snow. DEM1A is incomplete. Coarser terrain suggests 389 m relief but only 103 m of connected intermediate vertical. |
| HON-011 · 立科町 | All five bases and five ski-through variants fail snow. |
| A-01 · 長野市 and A-02 · 湯沢町 | No numbered overlap in either search window. |
| A-03 · 雫石町 and A-04 · 山形市 | All six directly intersecting lots in 雫石 and the single one in 山形市 overlap 国有林. |

## Evidence and limits

- [飯綱高原](https://ja.wikipedia.org/wiki/飯綱高原スキー場) and [土樽](https://ja.wikipedia.org/wiki/土樽スキー場) closed. Use a 300 m radius around the published coordinates. 土樽 is a lower snowbelt comparison. Buffer elevations describe surrounding ground.
- The [Tohoku OSM extract](https://download.geofabrik.de/asia/japan/tohoku.html) yielded additional ways with aerialway and abandoned=yes. Use a 100 m buffer around four ways per site. 雫石 is lift-only evidence. [スノーパーク面白山](https://ja.wikipedia.org/wiki/スノーパーク面白山) was reported suspended as of November 2025. Each map entry links to way histories. Geometry © OpenStreetMap contributors, ODbL.
- Search the GSI pin municipality only. Existing outlines include legacy AMX unions and buffered lift lines. Numbered public-coordinate surfaces are grouped by 所在 and 地番. The window includes the area envelope plus 0.003° and one shared-edge ring within that window. Missing geometry, arbitrary coordinates, unnamed strips, other municipalities and farther neighbours remain unresolved. Coverage is a geographic area ratio. HON-003, 011 and 020 exceed 99.99% but have small residual gaps.
- [MLIT A13](https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-A13.html) 2015 layers 08 and 10 exclude any positive area on a whole lot from the base. Layer 09 records private forest **planning** overlap. It cannot distinguish private title from prefectural land. A12 layer 06 is an additional agricultural exclusion. The variant adds directly adjoining protection-affected lots without clearing. Entire-lot geometry is an upper bound on skiable space. Corner contacts and multipart connectors are excluded. No usable prefectural exclusion or title proof was established.
- Every site and assembly uses the Tohoku v2 snow floor for diagnostic screening, including sites outside Tohoku. The lowest sampled point uses the G02 annual maximum normal with threshold 125.5 cm and standard error 8.22 cm. Complete GSI DEM1A is averaged onto 5 m local grids. Otherwise DEM5A and DEM10B are provisional. Twenty site areas use DEM1A. Each lane checks snow, DEM completeness, 150 m relief, sustained steepness and connected return in order. The fall-line diagnostic follows 30 m chords. These are preliminary checks, with no policy or ranking changes.
- Existing routes provide one-way modeled cat and tracked lengths. New sites and groups use OSM road distance from the low point. No group reached operating review for verified winter roads, full round trips, surface lifts, storm refill, 3–5 day capacity or views.

## Reproduction

From the repository root, run `python scripts/snowrecon_honshu_swarm_a.py all` with the project dependencies, internet access and an empty local `.scan` cache. The main MOJ manifest and two supplementary hashes pin downloads in memory. Subcommands accept a five-digit municipality code, two-digit prefecture, `terrain`, `groups` or `publish`. GSI and OSM are live services. Site road context can reuse the original Honshu cache. Review changed source labels before updating the privacy digest.

Run `python -m pytest tests/test_snowrecon_honshu_swarm_a.py`, `python scripts/check_snowrecon_privacy.py` and `node scripts/check_snowrecon_honshu_swarm_a.cjs` for the focused checks.
