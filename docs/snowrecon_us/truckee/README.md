# Truckee–Donner and North Tahoe

**Three new terrain leads, one mapped-lift control and three capacity near misses.** Each of the four passing sites is a different single parcel. These are terrain screens. Confirm title, availability, winter access and permits before pursuing any of them.

| Window | County | APN | Latitude, longitude | Supported vertical (m) | 15–25° return (m) | Days for four |
|---|---|---|---|---:|---:|---:|
| Donner Summit | Nevada, CA | 017020001000 | 39.350846, −120.299732 | 161.20951804926563 | 179.56438722992152 | 5.90 |
| North Tahoe | Placer, CA | 090-010-011-000 | 39.296273, −120.016098 | 331.4833984375 | 181.7608270704859 | 3.31 |
| Sierra Buttes edge | Sierra, CA | 013-040-007 | 39.585457, −120.487496 | 220.275634765625 | 151.59871754178994 | 3.20 |
| North Tahoe, control | Placer, CA | 080-260-013-000 | 39.249479, −120.151363 | 365.53125561214983 | 388.32901371923026 | 3.46 |

All four meet the shared US gates. Two mapped lifts cross the control. We excluded it from the three leads. A map without lifts does not establish a site is undeveloped. The Sierra County return clears the cutoff by less than 2 m. The Donner Summit vertical clears by about 11 m, less than the fit's standard error. Both warrant field checks.

## Coverage and method

[Station fits](fits.md) were published before parcel acquisition. Each California parcel used its centroid and Carson's 60 km CA/NV SNOTEL sample calibrated to McCall. The three north Elko backup windows used the shared US fit. The middle Elko window starts at −115.22 to avoid the Jarbidge window. No Elko parcel reached route analysis.

The [report](report.json) counts intersecting records by window, so boundary parcels can appear in more than one input count. California returned 3,744 records after the source area filter. Of those, 1,049 met the potential-private screen. We considered 689 adjoining pairs alongside singles. Of 21 routed candidates, ten missed the return cutoff, four passed and seven were near on capacity. Selecting one alternative per APN retained four passes and three near misses. North Elko returned 80 records, two potential private singles and no qualifying pairs.

The [cards](plots.json) retain exact measurements. We used the California statewide public parcel view and Nevada water resources parcel map, then verified finalist IDs countywide without any area filter and compared their polygons. The screen uses single polygons of at least ten acres with centroids inside each window, at least 30 m of shared boundary for pairs, and a 200 ha pair ceiling. The 20 m USGS 3DEP raster must cover the geometry. Above-floor capacity uses the shared four-rider model. The cat and intermediate route tests cover the whole parcel. A single measured miss of at most 5 m requires every other gate to pass for discretion.

[PAD-US 4.0](https://www.sciencebase.gov/catalog/item/652d4f80d34e44db0e2ee45c) fee land of every non-private type counts toward the 1% overlap limit. TIGER 2025 AIANNH intersections are excluded. Road distance is to TIGER 2025 primary, secondary and local roads in the study counties. Zero means an intersection, with no inference about winter access. The lift check uses [OpenSkiMap](https://openskimap.org/) lift lines, © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL.

## Nevada follow-up

[Assembly and forest evidence](evidence.json) records 14 adjoining parcels sharing at least 20 m of boundary with one of the three existing pairs. Each alternative adds one parcel to the original pair. Five Ruby alternatives and seven Mount Rose alternatives pass on the 10 m follow-up grid. Mount Rose remains the Diamond Peak control. The Spooner alternative and one Mount Rose alternative fail sustained steepness. None of these is an independent new site.

The three original cards use the active capacity field `private_days`. The four-rider model reproduced all three values. Each is above three days. Their original 20 m results stay unchanged. Public terrain adds no private capacity. The separate forest diagnostic uses the Bitterroot 10 m method within 3 km, masks mapped wilderness and tribal areas, and reports unknown over-snow vehicle status. The nearest mapped Ruby Mountains Wilderness boundary lies about 3.22 km from the pair. A zero-length approach indicates a skiable edge cell, without implying a legal route.

Run `python scripts/snowrecon_truckee.py fits`, publish the table, then run `python scripts/snowrecon_truckee.py screen` and `python scripts/snowrecon_sierra_evidence.py`. The external cache is under `~/.cache/snowrecon/us/truckee`.
