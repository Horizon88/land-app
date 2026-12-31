# Return-first search in eastern Oregon and the Cascades

**Historical screen.** [SEARCH-GATE-2](../snowrecon_us_gate74_cascades/README.md) supersedes the regional verdict. The old mask missed Sweet Grass. Coverage remains partial.

[Phone inspector](../../docs/snowrecon_us/return-cascades/index.html) · 31 December 2026

**All 40 shortlisted routes lie on public land, including their bases.** PAD-US and BLM SMA agree on full coverage. SMA identifies 37 Forest Service routes and three National Park Service routes. The paths share 14 distinct endpoints. The 40 ranks are terrain comparisons, not 40 independent properties. The remaining 4,248 routes have no land decision.

## Calibration before screening

[Calibration](calibration.json) compares measured vertical to directed 10 m return vertical. The Deschutes pair and Snohomish use the published WEC and PNW footprints on cached USGS terrain. Kittitas and Whatcom use the exact comparisons from #556.

| Layout | 10 m drop (m) | Lidar drop (m) | Lidar / 10 m |
| --- | ---: | ---: | ---: |
| Deschutes pair | 218.818 | 261.405 | 1.195 |
| Snohomish | 245.245 | 139.500 | 0.569 |
| Kittitas | 224.353 | 89.960 | 0.401 |
| Whatcom | 227.081 | 68.309 | 0.301 |

Klickitat 277 was checked first with these controls. Its original pair lacks complete lidar. The only fully covered alternative in #530, 03113011000100, had 19.463623046875 m of terrain return but zero vertical above the R0 floor. An above-floor ratio is undefined. The four usable comparisons do not support treating 150 m on the coarse screen as a lidar pass. The separate MT/WY lane owns the Sweet Grass recovery.

## Search area and route definition

| Mask | Qualified nodes | Full resolution windows | Starts reaching 150 m | Also have upper terrain |
| --- | ---: | ---: | ---: | ---: |
| [Eastern Oregon](../snowrecon_us_eor_mask/nodes.csv) | 3,051 | 614 | 79,939 | 265 |
| [Cascades](../snowrecon_us_cascades/nodes.csv) | 17,490 | 8,550 | 598,975 | 4,023 |

The prefilter uses 3DEP 1/3″ COG overviews at 8× reduction for the 2 km window relief and maximum height relative to the node floor. This can miss narrow highs. No tile was unavailable. The detailed grid uses 10 m centres, bilinear resampling, mask clipping and nearest-node floor interpolation. Each path must stay above or on the floor of every square it enters. The bottom node supplies the published floor, station count and r².

[Corridors](corridors.geojson) are longitude, latitude and elevation in metres. For each start the directed D8 traversal keeps the lowest reachable endpoint in the 15–25° band, testing both local slope and downhill edge grade. It crosses node seams and forbids diagonal corner cutting. Ties follow fixed neighbour order. A connected uphill traversal from the top must gain at least 50 m on 25–45° terrain inside a 500 m radius. Steep share counts reachable upper cells over 35°. Starts on the same line can share a tail. We retained them to avoid changing the ranking unit. This is a terrain screen, with no route, capacity or safety verdict.

We tested containment against 32 available measured records, including [frozen #556 polygons](measured556.json). Zero whole-line matches and zero mask-edge exclusions. Ledger entries without a published matching polygon cannot establish containment. Ranking uses return vertical then upper gain. No cadastral query preceded the frozen shortlist.

## Land and operating terrain

[Top 40](top40.json) records route length, public coverage, base, parcel intersections and operating terrain distance. Oregon uses county layers. Washington uses county parcel geometry in Current Parcels. Of 51 intersections, 40 contain the base or at least half the path. Some parcel IDs are missing or unusable. Five routes have no intersecting parcel in the layer. Neither condition was used to infer public ownership. Both federal maps independently cover the full paths. No private lot survived to require a boundary exception, adjoining block, owner comparison, lidar or travel check. [Rule 7 handoff](handoff.json) is empty. WA DNR's prior 403 stands. No state lidar or LAZ was used.

OpenSkiMap operating footprints or associated buffered runs and lifts touch nine Clackamas routes. The inspector moves these to the end and keeps their terrain ranks. Other affiliations remain unresolved. No passes, owner data, registry requests, claims, tier changes or scoring changes.

## Reproduction

Use the existing GIS environment with PYTHONPATH=scripts. Set RETURN_WORK to an empty scratch directory. Build scripts/snowrecon_return_cascades.cpp as a C++17 executable with optimisation. In snowrecon_return_cascades run calibration first. For each of eor and cascades run prefilter, ranges and raster. Run the executable in the corresponding scratch subdirectory with stdout redirected to paths and stderr to counts. Run shortlist before land, crosscheck, ski and publish. Replays rely on the existing shared NOAA, USGS, PAD-US and OpenSkiMap caches. Preserve those files. Remove only scratch copies after each batch.

[Terrain transfers](runs.json) used 229,528,619 and 314,555,303 bytes. [Land queries](land-sources.json) used 10,316,858 bytes. Minimum logged free space was 25,571,827,712 bytes. The browser checks exercise the terrain selector and all 40 profiles at 390 and 1280 px. No measured blocks were created for Keep, Pass or pins.
