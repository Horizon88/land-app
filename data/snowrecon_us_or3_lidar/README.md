# Deschutes #3 and residual evidence, 30 December 2026

**Deschutes #3 remains lidar pending.** The 1 m Pole Creek files downloaded successfully. Neither contains valid elevations on 1710000000103. All 146,895 required 3 m analysis cells are missing. The existing screening label is unchanged and is not lidar confirmation.

The Oregon adjoining-lot ledger identifies a connected five-lot block, with 1710000000101 touching each of the other four. Common ownership is unknown. Of 31 nonempty subsets, 20 connect (5 singles, 4 pairs, 6 triples, 4 fours and 1 five). The other 11 are listed individually in results.json. Only 109 of 5,671,022 cells on 1710000000101 have data. The other four lots have none. All 20 layouts lack complete coverage, including the preferred one-to-three-lot alternatives. No vertical, return, steep exposure, transport, road or capacity verdict was calculated from incomplete terrain. No new lead, tier or claim.

## Source checks

| Native USGS product | File bytes | Result |
| --- | ---: | --- |
| OR_PoleCreek_2013 x61y489 | 69,225,583 | Identical pixels and grid |
| OR_PoleCreek_2013 x61y490 | 100,837,908 | Identical pixels and grid |

The earlier HTTP 500 did not recur. All 24 range requests including two size probes returned 206. The #436 conversion compares array SHA-256, type, shape, nodata, CRS and transform. The mosaic includes a 150 m route margin. The required mask covers private geometry plus 5 m. Three narrow PAD-US strips were removed from terrain, with depths, areas and UTM zone 10 bounds in results.json. The common R0 floor is 1392.8977991218237 m.

[Oregon's public viewer](https://gis.dogami.oregon.gov/maps/lidarviewer/) and its bare-earth image service returned anonymous downloads. The catalog includes OLC ODF Private Forest Accords 2023 (November 2022 to June 2023) and the 2017 Pole Whychus Creeks project. The default mosaic can mix acquisitions. The 3 ft export was tested only for calibration, converting feet to metres and resampling onto the original Baker grid. The one measured Oregon COG site available, R2-OR-10S43E02300, differed by +0.00439453125 m above floor and −0.0262451171875 m on return. Both steep runs measured 42.426406871192846 m. A second independent control is required. No state mosaic values were substituted at Deschutes.

## Remaining sites

- Jefferson remains pending with 14 of 335,990 required cells missing. Querying the missing cells' envelope returned zero USGS DEMs, two 2018 DNRC point-cloud tiles without a validated replacement surface and three State Library tiles from the original Jefferson 2018 survey. No second usable project or gap filling.
- Nevada 8090013 has no R0 floor for any of its 16 layouts. Four of six nearby GHCN matches qualify. Stations 1243 and 1244 lack complete snow histories. The only AWDB-only station, 1310:NV:SNTL, is location-blocked. No alternative floor was used.

Run `python scripts/snowrecon_or3_lidar.py` with the existing snow history and station caches and a fresh OR41_WORK scratch directory. The run used 183,276,262 bytes including probes and discovery, under 2 GiB. Free disk started at 8,072,650,752 bytes, reached 7,156,432,896 bytes during downloads and was 6,772,019,200 bytes at publication. See sources.json for URLs, response sizes, request attempts, hashes and calibration.
