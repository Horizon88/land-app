# Adams 157 and the western ranks · 31 December 2026

**Adams remains on resort review.** The two- and three-lot layouts share one recorded mailing block. The comparisons below leave scores, claims, tiers and the live screen unchanged. Title, deed and exchange limits, easements, winter road access and sale status are unknown. The 0 m road gap does not establish winter access.

## Resort checks before terrain

- Following the v20.60 method at 7d12026f, intersect 2025 TIGER Adams and Valley county boundaries with operating [OpenSkiMap](https://tiles.openskimap.org/geojson/ski_areas.geojson) polygons. Use a fixed 25 m buffer around operating runs and lifts where an area polygon is unavailable. Six polygons, 82 run features and no additional lift features contributed. Include six intersecting OSM winter-sports, piste or resort areas from the Idaho extract. The nearest mapped footprint is 5789.21341724992 m from the triple. This is not an official permit boundary.
- The in-memory reference used positive-area intersections, including boundary parcels. Adams supplied 26 parcels (10 distinct records, eight complete mailing tuples). Valley's public county layer lacks the full address, so Idaho's statewide parcel layer supplied 1176 parcels (726 distinct records, 721 complete tuples). No exact normalized name or full street including unit, city, state and ZIP5 match. Grouping requires the same name and complete tuple. Incomplete rows cannot establish a block. Registry identities are never stored.
- The [IRS Idaho EO file](https://www.irs.gov/pub/irs-soi/eo_id.csv) yielded 272 records under subsection 07, NTEE N68 or exact operating area or operator name. Neither exact name nor full mailing tuple matched. Care-of alone never qualifies. This cannot rule out an unlisted development affiliate.
- [County GIS](https://www.co.adams.id.us/department/assessor/gis-maps), [planning](https://www.co.adams.id.us/departments/planning-zoning), county subdivision fields and the ArcGIS catalogue were checked. The three zoning search hits were flood studies. No applicable zoning, PUD or subdivision polygon was verified. The four focus lots have no recorded subdivision, improvement or high-value flag (three times the local median positive assessed value per acre). A built-out resort subdivision requires a subdivision and resort link.
- No operating overlap or affiliation hit. No official permit polygon or approved alternative. The handoff therefore holds rule 7 pending verification. The seven Getting-there fields reproduced independently for the pair and triple.

## Adams comparisons

RP17N02E030800 + RP17N02E040001 returns 170.1595458984375 m with 3.0761443313877455 days. Adding RP17N02E090001 keeps that drop and gives 5.91919365972657 days. Both cat and descent routes avoid sustained steep cells. Each has 200 m² of terrain exposure above the return. This is not an avalanche forecast.

The expanded four-lot ledger covers 15 parcel IDs and their IDL overlaps. The additional same-block neighbour RP18N02E342400 has a 4.608130809501899 m² sliver at 0.015222056517488255 m depth with RP17N02E030800. No forest feature intersects its 0.001° expanded envelope. It is outside the 80 original holds. The highest mapped forest corner is RP17N02E080001 at 1837.8426513671875 m, 0.9284129171109761 m from forest. That lot remains on boundary review.

For each hold, remove every lot deeper than 5 m on any one of PAD-US, BLM SMA and IDL. Of 80, two empty out and eight disconnect. The 70 connected results reduce to 19 exact sets. Twelve reuse #503 and seven were measured on its identical raster and floor. Three new four-lot sets clear numerical gates only. No larger layout replaces the pair.

## Other dropped-lot comparisons

| Frozen rank | Earlier holds | Distinct remainders | Maximum return m |
|---|---:|---:|---:|
| 95 | 4 | 2 | 74.9832763671875 |
| 103 | 2 | 2 | 81.5064697265625 |
| 109 | 1 | 1 | 72.84033203125 |
| 124 | 18 | 18 | 102.271240234375 |

All 25 fall short. The 23 distinct results include 14 from #491, one from #503 and eight fresh Valley measurements. Valley uses the original state geometry solely for comparison. Its county identity hold remains. In sites.json follow each removals entry to its exact layouts key. Each result records the source, parent R0 fit, gate margins, routes, exposure and travel. New Idaho raster hashes must equal their parents before measurement.

## Non-Montana ranks 171–210

Twenty centroid fits preceded new Washington terrain work. Seventeen fail the six-station or r² ≥ 0.4 requirement within 60 km. Only SNTL stations with GHCN USS records count. No floor was borrowed. No Bonner, WEC or Nevada lot advanced to measurement. Those checks stay unresolved.

Three Washington comparisons used pixel-verified USGS native 1 m data. No PDAL or state fallback. Yakima's Name field repeated the assessor number. Cowlitz required authentication (499), so the state parcel geometry stands. No neighbour ownership inferred. The SMA envelope request failed with HTTP 500, so intersecting public features were queried by object ID.

| Rank | Return m | Binding issue |
|---|---:|---|
| 178 | 114.30450439453125 | No area above floor, also short on return |
| 183 | 103.3338623046875 | 46.6661376953125 m short on return |
| 196 | 262.16546630859375 | No area above floor, zero days |

## Verification

Run `node tests/rank61_replay.cjs --check`, `python scripts/snowrecon_rank61.py check`, `python -m pytest -q tests/test_rank61.py` and `node tests/rank61_browser.cjs`. The ranking is pinned to b9b95575. A live replay requires a fresh empty INLAND_WORK, the #503 road, travel and GHCN caches, cached TIGER, Idaho OSM and OpenSkiMap extracts, and Git object 0976fbab for #491. Run `python scripts/snowrecon_rank61.py replay`. Review changed inputs before republishing.

sources.json records HTTP requests, USGS window reservations, native pixel checks and disk samples. Total metered transfers were 977271437 bytes. The largest run was 402945128 bytes against 2147483648. Free space went from 44 GiB to 40 GiB before scratch cleanup. Shared tiles retained.
