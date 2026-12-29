# Snake and Schell Creek ranges, White Pine County

## Centroid fits before parcel acquisition

Shared US calibration at the fixed 60 km radius. The full-precision values and window bounds are in [fits.json](fits.json).

| Window | Latitude | Longitude | Stations | R² | Floor (m) | SE (m) |
|---|---:|---:|---:|---:|---:|---:|
| Snake South | 39.0 | -114.35 | 6 | 0.609388 | 3065.88 | 177.65 |
| Snake North | 39.325 | -114.3 | 6 | 0.613902 | 3079.68 | 209.41 |
| Schell Creek | 39.3 | -114.64 | 7 | 0.618874 | 3067.90 | 172.41 |

## Screening result

**0 pass rows and 0 distinct pass sites.** No parcel remaining after the land exclusions reached even the fitted floor minus one standard error. The highest sampled Schell Creek cell on those parcels was 2723.502685546875 m. Its lower screening bound was 2895.486788562009 m.

| Window | Records | Outside | Public | Tribal | Potentially private | Above floor | Assemblies |
|---|---:|---:|---:|---:|---:|---:|---:|
| Snake South | 19 | 1 | 18 | 0 | 0 | 0 | 0 |
| Snake North | 8 | 0 | 8 | 0 | 0 | 0 | 0 |
| Schell Creek | 107 | 0 | 66 | 0 | 41 | 0 | 0 |
| Total | 134 | 1 | 92 | 0 | 41 | 0 | 0 |

This quick screen covers terrain-selected envelopes in three windows. It does not establish countywide coverage or private title.

1. At each window centroid, use the shared US snow fit. Find connected 20 m USGS 3DEP cells at or above the floor minus one standard error with at least 150 m of vertical above the fitted floor.
2. Request only APN and geometry from the Nevada Division of Water Resources for the enclosing rectangle in White Pine County. Check the parcel area inside the study window. Exclude TIGER 2025 AIANNH intersections and more than 1% combined PAD-US fee overlap. Every classification except PVT counts as public, including state, local and unknown types.
3. Check every DEM cell touched by the remaining parcel geometry. Stop before assemblies, road, route, storm and capacity analysis when none reach the lower screening bound. There are no discretion, near or unverified cards. Joining parcels cannot raise the highest cell. The shared five-metre discretion rule cannot bridge this gap.

The existing Western deck loads [an empty shard](plots.json). [Aggregate results](report.json) contain no parcel attributes. No other deck receives new cards.

## Replay

Run `python scripts/snowrecon_snake_schell.py fits` from the repository root and publish the fit table before running `python scripts/snowrecon_snake_schell.py screen`. The fit table was published in commit `b8c4fbda`. Local spatial inputs stay in `~/.cache/snowrecon/us/snake-schell/`. If a future run finds eligible terrain, the script stops before writing an empty result. Those sites require full gate evaluation.

The overlap test uses 254 windows pinned to source commits. It extends the inventory in PR #190 with the Central Cascades, Bear River and Pioneer, and Swan and Big Belt windows.
