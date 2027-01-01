# Alaska block review · 31 December 2026

**All ten cards stay AK-0 unverified.** None qualified for an R0 snow floor. No mosaic was acquired or new terrain measured. Returns and dry days below come from the [original terrain analysis](../snowrecon_ak_blocks/README.md). Snow capacity remains unknown.

## Snow before terrain

[Centroid results](floors.json) use the published Alaska Albers parcel-union centroids. The offline [AK-0b inventory](../snowrecon_us_ak_snowfit_2.md) dated 29 December 2026 supplies 37 eligible GHCN USS records. The shared R0 fit needs a positive slope, at least six stations within 60 km and r² ≥ 0.4. The replay reproduced all nine qualifying Southcentral grid indices. No centroid coincides with one or shares its station set. No regional floor was borrowed.

Both Anchorage rows had seven stations but r² 0.33872380773015465. Kenai's five-lot layout had three stations and r² 0.8937685256448592. The second Kenai and both Mat-Su rows had none. Both Valdez rows had two. The Fairbanks rows had zero and one respectively.

## Priority sites

The [audit](audit.json) retains exclusions and prior SMA strip or review measurements. The ledger tables cover the selected lots and every mapped neighbour within 5 m. Distances, shared edges and overlaps use EPSG 3338. Corners alone do not connect layouts. Block numbers are local to each borough and indicate exact normalized identity matches only. Combinations include at least one original lot and at most five lots. Unmeasured combinations retain the failed floor as their reason. No lot replaces a previously measured layout.

| Ledger | Features queried | Lots in ledger | Connected sets | Existing terrain records |
|---|---:|---:|---:|---:|
| [Anchorage](anchorage.json) | 36 | 19 | 3 | 2 |
| [Kenai](kenai.json) | 25 | 22 | 109 | 13 |
| [Fairbanks](fairbanks.json) | 38 | 16 | 2 | 1 |
| [Mat-Su snapshot](matsu.json) | 15 | 15 | 145 | 7 |

- **Anchorage:** the two lots match each other. All 17 neighbours differ. No matching addition can improve the original layout. DGGS Anchorage 2015 via NOAA 8431 gives 153.15997314453125 m return and 1.4217191126616693 terrain-only days against three required. The measured single 02012103000 gives 153.1600341796875 m and 1.219103403867748 days.
- **Kenai:** three distinct blocks. The five-lot IfSAR return of 148.93002319335938 m misses by 1.069976806640625 m. Of existing same-block measurements, 19102056 + 19113040 + 19113056 ties for the longest return at 120.800048828125 m and gives the most dry days at 2.400125532116659. Both routes avoid sustained steep terrain, with a 226.27416997969522 m steep section elsewhere and a 973.4511614364327 m road gap. This is a historical comparison only. Neither return nor capacity clears.
- **Fairbanks:** two different recorded blocks. Historical Fairbanks QL1 2017 lidar gives 141.53439331054688 m return, short by 8.465606689453125 m. Capacity also falls short.
- **Mat-Su:** the current maps.matsugov.us service timed out. The 2022 public OptOut snapshot suggests one block. Treat its combinations as provisional pending current verification. The published IfSAR return is 129.82000732421875 m.

## Sources and limits

The [source ladder](ladder.json) uses each full site envelope. USGS 3DEP returned zero 1 m products for both Kenai and Mat-Su, so there were no native pixels to compare. The public DGGS portal accepted read-only spatial queries without login. Kenai had no lidar DTM. Mat-Su's DTM 77 appeared only in the 77049 envelope. The separate metadata bundle 193 described point clouds. No full coverage, spacing or independent controls were established. Another project requires two independent controls, each within 0.5 m on both vertical and return with unchanged steep class. IfSAR never establishes a pass.

The [operating footprint screen](footprints.json) uses the published geometries. Ledger distances use refreshed borough polygons and can differ slightly. The #505 method uses operating polygons or a fixed 25 m buffer of runs and lifts. Positive overlap or distance ≤ 5 m triggers exclusion. Greater distance cannot clear an official boundary. The Alaska IRS comparison selected 142 organizations. Anchorage and Kenai returned no exact name or full mailing match. The other two boroughs have incomplete mailing evidence. No positive matches were found. [Municipal layers](zones.json) show no resort keyword on Anchorage zoning or subdivision intersections. Homer and Seward layers do not cover the Kenai lots. Local plat indicators alone cannot rule out development. Legal rights, easements, winter maintenance and sale status remain unverified.

The [absolute assessment checks](values.json) flag Kenai 19113056 at the shared $1 million total threshold. None of the nine lots with values reached the $500,000 building threshold. Mat-Su assessments and the per-hectare benchmark remain unknown.

Original card travel records remain in the [access inventory](../../docs/snowrecon_access.json). No new layout is promoted. The other six cards receive only the snow check.

## Replay

From the repository root use an empty private SG_WORK directory. Include scripts, this directory, data/snowrecon_us_sweetgrass_rule10 and data/snowrecon_us_mt_cadastral in PYTHONPATH. Run floor64.py first, then ledger64.py, zones64.py, values64.py, ladder64.py, audit64.py and cards64.py. Run pytest here and on tests/test_ak_owner_blocks.py. Run controls.cjs and browser.cjs with Node. Preserve the shared tile cache.

The 5 GiB guard ran before acquisitions. Free space started at 38 GiB and stayed above 34 GiB at observed checks. Response meters recorded 1,026,775,372 bytes combined, below 2 GiB. No AWDB or NRCS call was made.

### AK-0 unblock note · 2027-01-01

NRCS AWDB is location-blocked from this host, and the GitHub Actions billing lock prevents a hosted workflow. One US-hosted run with AWDB access would allow the AK-0b AWDB versus GHCN equivalence test for the 51 matched SNTL stations and retrieval of the longer Jacks Peak and Porter Canyon, Nevada records. No request was made. Alaska remains AK-0 unverified.
