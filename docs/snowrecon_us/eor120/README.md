# Eastern Oregon forest corners

**No verified lead.** The two Baker layouts with sufficient return fall short of the minimum three days of tracked skiing. The other 13 native measurements reached at most 122.307129 m of return. No vertical discretion applies.

| Baker layout | Return (m) | Road (m) | Eligible stops | Days without refill | Short of 3 days |
|---|---:|---:|---:|---:|---:|
| B02035 + B02067 + B04405 | 186.711914 | 75.925 | 868 | 1.940426 | 1.059574 |
| B02006 + B02010 | 166.687988 | 292.501 | 136 | 0.723040 | 2.276960 |

Each site's eligible stops reach a single connected component under the 25° travel limit. See [capacity](capacity.json) for the full counts and [triple](B02035-B02067-B04405.json) and [pair](B02006-B02010.json) for the mapped routes, exposure and component floor checks. Both routes avoid sustained slopes over 35°. Avalanche safety remains unresolved. The two “further gates required” entries in [native](native.json) end here with insufficient capacity.

## Order and coverage

All 144 [prior extensions](prior.json) stayed at five stations. Before new screening, we checked 37 earlier sites and 345 layouts. Only B11280 qualified for a [native check](priority.json). Its 85.181396 m return started 454.084717 m below the floor.

| County | Inventory | Blocks including singles | Multi-lot blocks | Lots | New layouts | Qualified fits with estimates | Native shortlist |
|---|---:|---:|---:|---:|---:|---:|---:|
| Wallowa | 323 | 169 | 61 | 355 | 415 | 1 | 0 |
| Union | 172 | 82 | 27 | 150 | 180 | 149 | 0 |
| Baker | 353 | 228 | 84 | 554 | 486 | 281 | 15 |

Of 848 inventory entries, 507 had usable comparisons. Exclusions cover 220 public entries, 65 unverified, 52 ambiguous or missing polygons, one resort review and three prior resort exclusions. See each county's inventory, contacts, groups, cuts, reported and sets files by county code. Counts include comparisons with neighbours beyond the seed inventory. Grant and the Cascades were outside scope.

## Sources and limits

- Full county taxlot layers are linked in [Wallowa](41063.json), [Union](41061.json) and [Baker](41001.json). Baker used unique MapTaxlot to GISKEY matches in the county assessment view. Union used related tables 100 and 101. Wallowa used [NE Oregon parcels](https://services1.arcgis.com/754BERmVIq3RqSf8/arcgis/rest/services/NE_Oregon_parcels/FeatureServer/0), a matching taxlot, matching popup keys and a unique overlap of at least 99.5% of the larger area. Only this join used generalized comparison geometry. The Union and Wallowa snapshots date to 2022 and Wallowa includes 2021 values. Current title is unknown. Identity and mailing comparisons were made in memory.
- Matching records and positive shared edges define blocks. Public overlaps with both depth and width at most 5 m stay intact. Larger intersections are trimmed lot by lot. Connected subsets of one to three lots retain better smaller alternatives. “Qualified” refers only to the layout's own snow fit with at least six stations and r² of at least 0.4. No mask excludes land. Ranking gives each block one turn before repeats, using height above floor capped at 150 m, then best estimated return, then fewer lots.
- Three USGS catalog requests returned HTTP 504. The earlier check used its cached catalog result. The shortlist used public USGS project indexes. The native files record product URLs and coverage. We read aligned 1 m cells directly and used the #689 stop search on a 3 m grid. Starts must meet the site floor and roads must be within 1,000 m.
- [Record checks](comparison.json) and [map checks](overlay.json) found no resort trigger on the two longer returns. Parent companies, subdivision status and club ownership remain unresolved. Neither layout showed an improvement or high-value flag. The triple's record indicates a company or LLC and the pair's type is unknown. Mapped easement intersections were zero. Deed restrictions, exchange history, legal access, winter maintenance and sale status remain unknown. Seven travel distances accompany the measurements. Neither site was reported or picked for a peak photo.

## Verification

Run the offline tests from the repository root with `PYTHONPATH=scripts .venv/bin/python -m pytest -q tests/test_eor120.py` and `NODE_PATH=.west/node_modules node tests/eor120_browser.cjs`. The [meter](disk.json) records 456,749,233 bytes transferred and 661,319,680 bytes of scratch removed.

For a new survey use an isolated empty output directory with the shared terrain caches. Run the snowrecon_eor120 acquisition once, then land120 with all three codes and native120 for the earlier sites. Call land120.generate(code, False) before rank120.screen(code) for each county. Use rank120.shortlist() or its fallback() for catalog outages. Run dd120, routes120 and publish120 in sequence, rebuild dossier targets, then use the acquisition script's cleanup command. Public records can change. Automatic workflows remain disabled.
