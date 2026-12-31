# Utah checks, 31 December 2026

This report adds evidence to nine existing cards. It changes no score, tier, claim or lead. See the adjacent JSON files for exact measurements, source URLs and seven travel distances per card.

## Weber, rank 151

| Lot | Microsoft footprint m² | County residential / commercial improvements | Improvement value | UGRC houses | Latest NAIP | Market USD | County class ratio | built_on |
|---|---:|---|---|---:|---|---:|---:|---|
| 230110005 | 0 | 0 / 0 | Not itemized | 1 | 2024-07-10 | 1,680,000 | 0.0875× | conflicting |
| 230110010 | 0 | 0 / 0 | Not itemized | 1 | 2024-07-10 | 1,532,930 | 0.0875× | conflicting |
| 230110030 | 0 | 0 / 0 | Not itemized | 1 | 2024-07-10 | 38,780 | 0.0875× | conflicting |

The Esri Microsoft footprint layer was published on 2018-10-12. The metadata changed on 2021-03-29. The underlying capture date is unknown. The 2026 county layer gives null floor areas. UGRC gives null square footage and construction year, an effective year of 2026 and no primary-residence flag. The latest public NAIP acquisition intersecting each lot is a visual reference only. Occupancy is unknown. The first two totals trigger the absolute warning. The density ratios use the same positive-value agricultural cohort as the prior audit and all fall below 3×.

The best option by lot count is **230110005**. All three exact sets clear the terrain gates. House flags have no effect on that comparison. The measurements come from the [existing lidar ledger](../ut-follow/RICH-UT-WEBER-230110005.json) on the same native 1 m grid at a floor of 2180.0187981481513 m. The triple extends the crop 480 cells east on the same four source tiles.

| Layout | Capacity in days | Return in m | Mapped road link in m |
|---|---:|---:|---:|
| 230110005 | 6.045492900890252 | 166.82421875 | 535.4041122946056 |
| Add 230110010 | 7.755102958569017 | 166.82421875 | 535.4041122946056 |
| Add both 230110010 and 230110030 | 7.712726035895615 | 166.82275390625 | 533.6467529817248 |

All three have zero mapped parcel-to-road gap. The pair adds 1.7096100576787654 days. The triple shortens the connected route by 1.7573593128807943 m relative to the single. [Legal access, winter service, deed limits and sale status](../ut63/RICH-UT-WEBER-230110005.json) remain unknown.

One delayed retry per zoning and subdivision endpoint returned no Weber zone and FR-40 for Rich's previously trimmed footprint. Neither county yielded a named subdivision for the checked lots. Official boundaries and affiliations remain unresolved.

## Ranks 267 through 310

All eight assigned ranks lack an R0 floor. San Juan has only two stations. The others miss 0.4, including Wasatch at 0.39002026540032825. No new terrain or lidar evaluation was warranted.

The Summit all-use screen hit two 25 m buffers. Both features list hiking and fat biking only, with no ski area link. One crosses the lot for 2109.4824815140237 m and the other stops 2.776066538631954 m away. The nearest Nordic trail buffer stops 6.469178191688026 m away. Wasatch's nearest operating polygon is 10491.842245750122 m away. Neither distance clears a site. County maps timed out and state layers lack full identity fields, so exact comparison against the IRS and Weber records could not be completed. Both require county zoning, cadastral and official operating-boundary verification.

## Reproduction

Run `node scripts/snowrecon_ut65.cjs` for the frozen ranking, `python -m pytest -q tests/test_ut65.py` for offline checks and `node tests/ut65_browser.cjs` for Chrome with Playwright. To acquire a new run, set SNOW_NEIGHBOUR_WORK to a fresh private directory and run `python scripts/snowrecon_ut65.py collect`. Use `publish` on the same scratch to rebuild without network requests. The run log records reserved bytes and disk samples.
