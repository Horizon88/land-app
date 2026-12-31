# Montana ranks 34–48

No new leads. [Ranking](ranking.json) is a 50-row replay of #461 at b9b95575 filtered to the assigned sites. Rank 43 cites the exact #406/#416 triple and rank 47 cites #414. Neither was remeasured.

| Rank | R0 stations | Adjoining records | Layouts | Outcome |
|---|---:|---:|---:|---|
| 34 | 3 | 10 | 2 | No R0 floor |
| 37 | 5 | 10 | 16 | No R0 floor |
| 38 | 4 | 21 | 2 | No R0 floor |
| 41 | 9 | 20 | 4 | Rule 10 unresolved, no measurement |
| 44 | 5 | 5 | 1 | No R0 floor |
| 45 | 8 | 4 | 8 | Return improves, still fails |
| 48 | 4 | 4 | 2 | No R0 floor |

[Site evidence](sites.json) includes each gap ledger, station list, contacts, layout keys and getting-there distances. The R0 check uses the parent parcel centroid, or the published Clearwater union, and cached GHCN USS observations within 60 km. Five sites lack six eligible stations. Their Terrarium figures and route context come from the existing terrain and route files. No new raster work, lidar verdict, exposure, capacity or vertical above snow floor for those sites. Legacy return margins alone cannot establish discretion.

## Madison

Three distinct in-memory ownership matches require separate blocks. The #469 OSM check found no resort polygon intersection or direct affiliation match. Nearest winter-sports polygon distance is 201.54371833151833 m. One association flag and one improved-property flag require review. The county subdivision service returned four positive intersection areas across two lots. Those intersections alone cannot establish a built-out resort subdivision.

The county ArcGIS search for zoning returned emergency service zones, channel migration and PublicMap. None established land-use zoning. Parent, manager and developer checks blocked at Montana SOS in #469 remain on the [manual list](handoff.json). No terrain work was authorized on this unresolved footprint. No verdict from a different Madison lot set was applied.

## MT-O19

Two original USGS 1 m COG windows covered the footprint and 5 m buffer without missing cells. No conversion, PDAL or coarse fallback. The #472 evaluator computes routes on the 3 m analysis grid, with #453 exposure on the native grid. The seven primary layouts share a 1907.3879356581638 m R0 floor. The four-lot reserve includes the boundary-review lot.

Adding 13187103101020000 and 13187110101010000 improves return from 84.9744873046875 to 145.2567138671875 m. The 4.7432861328125 m miss is inside the return tolerance, but vertical above floor is only 83.16089246683623 m. The second miss of 66.83910753316377 m rules out discretion. Both routes clear sustained steep cells, so steepness warrants review. The road intersects the layout. Winter access remains unknown.

Only 13187102201010000 reaches the forest edge. Its highest eligible cell is 1981.882568359375 m at 0.8612977023929167 m from forest. Public overlap depth is 5.658343741315706 m, beyond the 5 m allowance. Measurements exclude public polygons and keep these comparisons separate from selection.

## Audit and replay

DNRC comparison fields stay in memory. For each root the ledger distinguishes edges, corners and overlap depth. The repeated all-nines DNRC identifier remains in the contact ledger as an unverified neighbour and is excluded from valuation lookup. Improvement flags use positive building value or improved property type. High value uses #451's three-times-median rule on positive total value per acre across the site and adjoining parcels with acreage. These are review flags only.

[Run log](sources.json) includes disk observations and the cumulative transfer reservation including retries. Replay in an empty scratch directory with the shared snow, Montana PBF, road and travel caches available.

```sh
mkdir -p .west/r53
node scripts/rank_mt53.cjs > .west/r53/ranks
node scripts/rank_mt53.cjs --verify
python scripts/snowrecon_rank_mt53.py floors contacts
python scripts/snowrecon_rank_mt53_screen.py
python scripts/snowrecon_rank_mt53.py affiliation records acquire measure publish
python -m pytest -q tests/test_rank_mt53.py tests/test_snowrecon_sweetgrass.py tests/test_exposure.py tests/test_rule10_us34.py tests/test_rank_broadwater_park.py
node --test tests/test_snowrecon_land_status.js
node tests/rank_mt53_browser.cjs
```
