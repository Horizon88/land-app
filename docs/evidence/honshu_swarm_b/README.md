# Honshu parcel reconnaissance · 28 December 2026

[Map](../../snowrecon_honshu_swarm_b.html) · [Measurements and polygons](../../snowrecon_honshu_swarm_b.json)

**Zero verified private sites.** One site in 平川市 survives this terrain screen. Both configurations require a registry check. No parcel in this sample has been verified for ownership, clearing rights, winter access or use for skiing.

## 平川市 · 小国和古婦沢

* **Strict screen, 地番 1-6 alone**. MOJ area 22.802 ha in local UTM. Mapped national forest, protection forest and A12 agricultural-zone overlap are all zero. Prefectural status unknown. GSI DEM1A covers the full lot. The measured low point is 40.534112° N, 140.682782° E at 353.6 m. The nearest eligible OSM road is 47.9 m away. G02 gives 210 cm. The 3 m grid has 184 m relief, 158 m of connected intermediate vertical and a longest steep run of 42 m. Across 16 grids the median return is 157.19 m and the lower quartile is 156.13 m. The maximum steep run across those grids is 59 m.
* **Base + ski-through, add 地番 1-3**. The lots share 502.2 m. The additional 12.673 ha has 0% mapped national forest and 4.40947% mapped protection forest. Reserve the entire addition for no-clearing review. The pair has 184 m relief and 157.18 m median intermediate vertical. The extra lot provides no measurable return advantage. The single lot is the simpler registry inquiry.
* Both lots are entirely inside A13 regional private-forest planning coverage (09), which includes public-sector holdings. The pair has no measured A10 park, A11 conservation or A15 wildlife-zone overlap. These 2015 layers cannot certify present boundaries. The base has a geometric T-bar line and a 596 m grade-limited cat path from the low point to the base-lot high point, yielding 154.3 vertical metres per round-trip km. No 15° tracked path was established. These are internal terrain diagnostics. Neither connects the 47.9 m road gap or demonstrates an existing route.
* Storm recurrence, 3–5 day capacity and views remain unmeasured. The repository's station-area and view-target lists for Japan batch are Hokkaido-specific. No score or HB promotion was issued.

## Search and first failures

PR #120 recorded 37 Akita near-misses (36 return, one steep). This scan starts from whole lots across 22 municipalities without resort buffers. It admits a protected adjacent lot in a separate lane, uses the Tohoku v2 snow test, and retests a close Iwate pair with third lots. Prior Akita overlap is possible. The 37 historical summaries lack parcel keys for exact deduplication.

1. Read 1,726,072 numbered lots grouped by municipality, 所在 and 地番 from public-coordinate sheets only. Unreferenced sheets and nonnumeric identifiers are excluded. Use single polygons of 2–80 ha (27,776). A point on each surface samples G02 annual maximum snow depth normals. 4,174 reach 125.5 cm, with 14 unmeasured among the size-qualified lots. Recheck at the actual terrain low point with the 8.22 cm standard error. The Tohoku threshold is an exploratory proxy in Niigata and Nagano.
2. Require touching boundaries with no overlapping area, at least 10 m shared edge, at least 15 ha combined, a single polygon spanning at most 0.022° on either axis and an eligible OSM road within 500 m of either lot. Of 1,079 pairs, test up to 80 per town by edge-to-road distance, breaking ties by larger area then lot order. Of 713 tested, 273 hit national forest, 212 next hit A12 agricultural zones and 94 had both lots intersecting protection forest. The remaining 94 strict and 40 ski-through pairs are hypotheses.
3. Select up to four pairs per lane per town in the same order, skipping already selected lots. For 53 pairs, use complete GSI DEM5A and request DEM1A if DEM5A is incomplete or native span reaches 145 m. Prefer complete DEM1A resampled at 3 m (23), otherwise complete DEM5A at 5 m (9). Leave gaps unresolved (21). The return is vertical range in one edge-connected 15–25° pixel component. No route has been surveyed. Use the repository D8 sustained steepness test. Round return to whole metres for the initial screen. Repeat the lead and close Iwate pair at 2, 3, 4 and 5 m with four grid offsets each.
4. Vehicle paths use eight-neighbour cell centres restricted to unprotected lots at 25° and 15° limits. Lift search uses the same unprotected footprint. Both checks are diagnostic. Geological hazards, road crossings, navigable line width, title, detailed permits and winter operations remain open.

| First stop | Strict | Base + ski-through |
|---|---:|---:|
| DEM gap | 12 | 9 |
| Low point on protected-lot side | 0 | 8 |
| Relief under 150 m | 7 | 1 |
| Sustained >35° for ≥100 m | 2 | 1 |
| Intermediate vertical under 150 m | 9 | 3 |
| Snow or low-point road distance over 1 km | 0 | 0 |
| Registry hold after terrain screen | 0 | 1 |

The additional single-lot check and four third-lot trials are outside this table. **八幡平市 古屋敷 99-7 + 99-8** measured 202 m relief and 144 m return (16-grid median 143.11 m, lower quartile 129.02 m). Adding 101-3 or 99-20 still gave 144 m. 99-2 failed A12 and 高畑 96-105 hit national forest. The only qualifying 盛岡市 pair failed A12. Sparse georeferenced mountain parcels limit coverage in the snowbelt. A zero count cannot rule out a town.

## Registry and sources

On 2026-12-28 the [G-Spatial catalogue](https://www.geospatial.jp/ckan/api/3/action/package_search) returned zero packages for each of 県有林 and 県営林. Searching each prefecture name plus 森林簿 returned five Iwate packages and none for Aomori, Akita, Yamagata, Niigata or Nagano. 森林資源管理図 returned the five Iwate planning regions. [Iwate's published inventory](https://www.geospatial.jp/ckan/organization/iwate-shinrin) had a maximum 56.37% join in the six-town PR #149 audit against a 90% gate. The [Akita forest service listing](https://ckan.pref.akita.lg.jp/dataset/050008_forest_001) did not supply a verified cadastral exclusion layer. Catalogue searches are incomplete. Obtain official prefectural boundaries and title checks before considering any clearing or ski-through agreement.

SnowRecon processed MOJ 登記所備付地図 2026 XML, [MLIT](https://nlftp.mlit.go.jp/ksj/) A13-15 (08/09/10), A12-15 (06), A10/A11/A15 and G02-12, [GSI DEM tiles](https://maps.gsi.go.jp/development/ichiran.html), and [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright) via Geofabrik Tohoku and Chubu 2026-12-26 extracts. Archive URLs and hashes are in the existing MOJ manifest and the supplemental sources file. The JSON includes surface digests and per-town funnels. Coordinates are longitude, latitude in JSON.

From the repository root with requirements and the Python osmium package installed, run `python3 scripts/snowrecon_honshu_swarm_b.py` with a private external `SNOWRECON_MOJ_CACHE`. The optional `publish` argument rebuilds from completed cached results. Review changed labels before updating the privacy digest. Run `node scripts/check_honshu_pairs.cjs` with Playwright and Chrome for the map check.
