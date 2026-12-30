# Monte Cristo · Rich County, Utah

**Winter vehicle access remains unknown.** Both mapped approaches to SR-39 cross the same two additional private parcel IDs. Establish a public right of way or recorded access across both before relying on the site. This evidence supplements [the Utah lidar audit](snowrecon_us_lidar_fsedge_ut.json). It leaves the three-lot site's steep review and Getting-there block unchanged.

## Road chain and winter risk

On 2026-12-30 the [UGRC road layer](https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/UtahRoads/FeatureServer/0) showed two continuous local road chains from near the lidar route endpoint on 12-05-000-0006 to SR-39 near post 53. The 2.521885514564443 m gap to the road endpoint is excluded. These are two traced options, with no claim of exhaustive coverage or vehicle suitability.

| Via UGRC feature | Full chain (m) | Outside the three lots (m) |
|---|---:|---:|
| 82167 | 3612.364819816539 | 1980.663181013626 |
| 82181 | 3556.531633933255 | 1924.829995130342 |

Both include 1631.7016388029128 m on the road lot. The earlier 1993.878452202381 m figure follows TIGER from the boundary to the priority network. The different datasets and starting points explain why the lengths differ. [Machine-readable evidence](snowrecon_monte_cristo_access.json) includes query parameters, feature counts, chain order by feature ID, measured intersections and offsets. Run `python scripts/snowrecon_monte_cristo_access.py` to refresh the spatial checks. Recheck the following notices independently. All were consulted 2026-12-30.

- [UDOT seasonal roads](https://connect.udot.utah.gov/current-conditions/seasonal-roads/) lists SR-39 Monte Cristo for winter closure, typically November through May or June depending on weather. The [May reopening announcement](https://connect.udot.utah.gov/2026/05/22/udot-announces-all-seasonal-roads-now-open/) confirms seasonal operation. Neither establishes the gate position relative to this junction. [Current status](https://udottraffic.utah.gov/seasonalroads) returned HTTP 403. Confirm access from the intended direction with UDOT.
- The junction falls on priority 3 segment 1437, object 7838. Its service status is null. The nine local road features are class 11 with no access code. The [Rich County Road Department](https://www.richcounty.gov/road-department/) mentions winter snow removal without identifying these roads. Confirm maintenance limits and snow storage rights. No length is certified plowed or unplowed here.

## Recorder and access checks

- Request the recorded plats, deeds, easement exhibits and amendments for 12-04-000-0001, 12-05-000-0004 and 12-05-000-0006 and the approach across **17-31-000-0001** (four fragments) and **17-30-000-0003**. Confirm continuity, beneficiaries, width, gates, commercial traffic, tracked vehicles and winter maintenance. A centerline intersection alone establishes no legal rights or common ownership.
- [Rich County Recorder and Surveyor](https://www.richcounty.gov/recorder-surveyor/) lists public inspection of survey plats during office hours and charges for copies. No recorded instruments were purchased or examined. Deed limits, exchange restrictions, ingress and sale status remain unknown. UGRC class is private. Owner type is unknown.
- The earlier PAD-US 4.0 easement screen found no mapped intersection on the three site lots. Its scope excludes the off-site title chain. Verify private easements separately and obtain any required USFS permission for public-land use.
