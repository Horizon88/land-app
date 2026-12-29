# Fairbanks and Anchorage terrain screen

[Open Plot Swipe](../../index.html#snowrecon-alaska). The first five Anchorage cards show the fewest terrain-ready lots in each group of overlapping layouts, breaking ties by longest return. Alternatives follow in ascending lot count. Two layouts belong to the same site if they share a parcel, including through a chain of other layouts. Site counts do not establish separate usable slopes, title, availability or rights of access.

| Borough | Road cells with qualifying terrain | Eligible kilometre squares | Masked features | Full tests | Longest non-steep return | Terrain-ready layouts | Distinct sites |
|---|---:|---:|---:|---:|---:|---:|---:|
| Fairbanks North Star | 20 of 23 | 926 | 7,710 | 270 | 115.90 m | 0 | 0 |
| Municipality of Anchorage | 8 of 12 | 426 | 8,183 | 3,029 | 212.94 m | 491 | 5 |

Four terrain-ready Anchorage layouts are single parcels and 487 are assemblies. Five additional assemblies have a 149.26 m return, 0.74 m short of 150 m. All 496 cards remain unverified. Both AK-0 and AK-0b leave Interior and Southcentral unvalidated, so the snow floor, snow-supported vertical and capacity are unknown. No R2 result affects a decision.

## What was measured

The [road tables](https://github.com/Horizon88/land-app/tree/2092102f8281e2b12d1026bd43e7449a2b3d6428/docs/snowrecon_us/alaska) were pushed before the first parcel request. The screen uses 25 km Alaska Albers cells, a 10 m grid and TIGER 2025 primary, secondary and local roads. Each qualifying kilometre square contains at least 150 m of elevation difference inside both the borough and the 1 km road buffer. Road proximity does not establish winter access. A slope split across squares may be missed.

The 3DEP terrain source is the Alaska IfSAR DTM, including the northern 2014 carryover products whose USGS metadata identify bare-earth terrain. In Anchorage the [DGGS 2015 bare-earth survey via NOAA](https://noaa-nos-coastal-lidar-pds.s3.amazonaws.com/dem/AK_Anchorage_DEM_2015_8431/ak2015_anchorage_dem_m8431_met.xml) takes precedence where valid. Each 3 US survey foot tile was sampled from its 8× overview, converted from US survey feet to metres and resampled bilinearly to the common grid. The resolution supports screening only.

Fairbanks uses PAN and Tax_Status, Anchorage uses Parcel_ID, Property_Type, Class and Land_Use. Land use never proves private status. Area is calculated in EPSG:3338. BLM management units supply only ADMIN_AGENCY_CODE and boundaries. A public or restricted interior overlap vetoes a parcel, even for narrow slivers. An undetermined code remains unknown. Full BLM private coverage is required for a private label. A Fairbanks taxable parcel with insufficient coverage and no conflicting designation can be a proxy. Public counts include nonqualifying tax classes. Native corporation parcels cannot form a site on their own. Counts per cell can overlap. Combined totals deduplicate service feature IDs.

The assembly search is heuristic. It follows shared edges of at least 20 m, growing by high point up to five members and by improving measured return crossings up to eight. Groups below the shared 145 m prefilter and Native corporation-only groups are omitted before routing. The diagnostic requires raw relief and a 15–25° return of at least 150 m each, road distance at most 1,000 m, a feasible transport route and no sustained steep run. A shortfall within the shared 5 m margin cannot make a diagnostic terrain-ready. Each report includes all routed inputs for replay. Binding counts use the first failed non-snow gate in shared evaluation order. Failed gate totals can overlap.

## Reproduction and disk log

Run each phase of `python scripts/snowrecon_ak_terrain_first.py PHASE BOROUGH` for `fairbanks` and then `anchorage`. Run `mask` for both and publish their tables before `land`, then run `screen` and `publish`. The screen accepts `--fit` pointing to an AK-0 or AK-0b JSON file and reuses local parcel inventories. Live inputs can change. Run `python scripts/check_ak_terrain_first.py` for offline replay and `node tests/ak_terrain_first_browser.cjs` for the two viewport checks.

The initial mask logged 7,994,011,648 free bytes. A later shared-disk drop below 5 GiB halted Anchorage processing. On resumption the ownership run started with 19,660,582,912 bytes free. Both screens were rerun. The Anchorage route run ended with 17,757,147,136 bytes free. Observed scratch usage stayed below 400 MiB against the 1.5 GiB cap. No partial result was published.
