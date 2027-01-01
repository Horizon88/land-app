# Pierce, Kootenai and Salmon · 1 January 2027

[Phone cards](index.html) · [Public source inventory](sources.json) · [Checks and disk log](summary.json)

No new lead, tier or claim. Alaska and Steens remain outside this replay.

## Pierce · pending_lidar_final

| Parcel | Missing 1 m cells | Original point-cloud products indexed |
|---|---:|---:|
| 0716291000 | 2,625,145 | 44 |
| 0718321000 | 2,635,190 | 63 |
| 0819261000 | 2,563,249 | 28 |
| 0819361000 | 2,559,431 | 33 |

[Four TNM queries and parcel evidence](pierce.json) · [County-area DEM inventory](pierce-projects.json)

The original buffered grid rectangles returned zero native 1 m DEMs. There was no raster to verify by pixel identity or by two independent controls. Washington DNR returned HTTP 403. Neither USGS public EPT inventory URL responded with data. The alternate EPT index had zero intersections.

The 2010 Pierce survey's LAZ envelopes cover every required cell on paper. The 2007–08 and 2002 Rainier sources cover at most 37,613 and 2,103,566 of the 2,635,190 cells on 0718321000. No corresponding reference survey appeared among 171 indexed county-area DEM products. Without that reference the required comparison cannot be performed. No PDAL surface was generated or accepted. Even full envelope coverage cannot establish 99% ground coverage. The strict check also requires actual paired errors, every one within ±0.5 m.

The #636 parcel checks include Crystal Mountain distances, other mapped operating areas, assessed totals and improvements. All four flag high value. Ownership, controlling interests and built-out subdivision status remain unresolved. A map cannot clear affiliation.

## Kootenai · no_same_owner_recovery

[All subsets, contacts, route checks and grid digest](kootenai.json)

Four adjoining timber or resource company lots matched on recorded fields in memory. The outside contacts were public or different records. Of 15 subsets, one pair is disconnected and 14 connected footprints were measured, including all singles. The four-lot addition gives 403.61513397602926 m supported vertical and a 143.494384765625 m return, 6.505615234375 m short. No discretion. The native array matches #636 grid native91-01 byte for byte. All valid pixel comparisons have zero differences. Each public source is tested per lot before union.

An independent search over the four-lot footprint followed every eligible downhill link on the same aligned 3 m analysis grid derived from the verified 1 m source. It propagated the lowest reachable endpoint from low to high, with no bottom snow-floor test. Across 166,285 directed links and 90,123 starts, none reached 150 m. The best path goes from 1418.8304443359375 to 1275.3360595703125 m. The measured layouts retain road reach, capacity, steep share, sustained steep length, exposure and both route checks. Steepness alone did not decide the result.

The four-lot S4 fit uses six stations, r² 0.9482581931856949 and floor 1319.7895291099082 m. The separate ASM-ID-EE6E217113BBA2B7 assembly remains floor_provenance_review under #491 with five stations at its centroid. No floor transfers between footprints.

## Salmon River, Lost River, Lemhi and Beaverhead · manual ownership queue

| Source | Result |
|---|---|
| Idaho public statewide parcels | Zero rows returned for both county filters |
| Alternate public Custer layer 55 | 6,628 features, 6,951 polygon parts after validation |
| Lemhi county service | HTTP 403, county coverage unresolved |
| RVR subset | 192 geometries, partial coverage only |
| IDL, BLM, PAD-US and tribal boundaries | Both #630 diagnostic county mask digests reproduced |

[40 ranked traces with exact outside lengths](Salmon/corridors.json) · [206 windows and S3 accounting](Salmon/coverage.json)

The IDL private category limits the search. It excludes mapped public SMA, PAD-US fee and tribal land. This private_by_exclusion screen cannot verify a parcel, title or common ownership. The unchanged S2-P module traversed the mask with the elevation halo intact. Of 325 distinct bottoms, 172 failed the provisional upper check before the 40th selection and 113 remained below the cut. The top coarse drop is 486.73881477554824 m.

All 26 Custer traces touch the alternate geometry. Seventeen are entirely covered. The maximum uncovered length is 0.014227798118683471 m. Ten of 14 Lemhi traces lie within the smaller RVR dataset. The remaining four lack that evidence. No owner information was acquired for these overlays. All 40 are ownership_unverified terrain evidence only, with no blocks, final floor, candidates or passes.

Each reported layout or trace includes distances in km to an airstrip, public, airline and major airports and three population centres. Deed and swap limits, easements, winter access and availability remain unknown. Resolve those, ownership, operating affiliations and building status before pursuit.

## Replay

Use a fresh absolute SNOW_NEIGHBOUR_WORK and the shared public caches. Run python scripts/snowrecon_recovery93.py from the repository root. The builder uses the two central full tiles and compressed blocks around outer windows. Live indexes can change. The guard checks df and stops acquisitions below 6 GiB. Metered usage was 1,130,990,367 bytes of 2 GiB.

The separate data/s2p90/calibrate90.py replay matched the pinned control in both modes, including the 70 baseline hashes. Sweet Grass retained 2236.420707153126 m floor, 482.558837890625 m return and 804.4054647218741 m vertical with steep review. Yellowstone Club remains excluded and last.
