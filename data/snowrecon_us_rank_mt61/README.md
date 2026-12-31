# Montana ranks 171–210 and Deer Lodge

## Deer Lodge, rank 135

**No qualified 1 m source.** The seven-lot assembly has a 2,135.109016233233 m R0 floor from seven stations. The five-lot reference is a distinct subset and its earlier claim remains incomplete. The seven-lot return on the older terrain does not verify any subset.

The 31 December 2026 check used the same 40,250,618 required cells as [#502](../snowrecon_us_rank_mt59/sites.json). The public layers, parcel contacts and block classifications are keyed there. The adjoining-lot replay matched the 22-entry ledger. Seven parents and eleven eligible neighbours contribute to 623 connected combinations of at most five lots. Every member must meet both the depth and width limits on all three sources. Lot 30137703101010000 has PAD-US depth 5.504118790118412 m and width 5.504814514160287 m. Its 159 layouts stay under boundary review. The other 464 await lidar. Lot 30147828101010000 has improvements and high assessed value.

| Source | Raw cells in mask | Accepted cells | Evidence |
|---|---:|---:|---|
| [USGS TNM](https://tnmaccess.nationalmap.gov/api/v1/products) MT_RavalliGraniteCusterPowder_2019_B19 | 0 | 0 | Two full native tiles published 2022-12-17. Same window grid and SHA-256 as #502 |
| [MSL quads](https://ftpgeoinfo.msl.mt.gov/Data/Spatial/MSDI/Elevation/Lidar/Quads/) Deer Lodge 2019 QL2 | 40,139,666 | 0 | Both return controls failed |
| MSL Powell 2019 QL2 | 111,321 | 0 | Second return control failed |
| USGS original LAZ | Unknown | 0 | No same-project product |

40,250,591 unique cells had state elevations before qualification. The two projects overlap on 396 cells and leave 27 blank. The tile inventory dates Deer Lodge to 2019-06-29 and gives no day for Powell. The state ZIP reads include only the directory tails, member headers and six hydro-flattened DEMs. Each member passed size and CRC checks. Coverage uses nearest native samples on the fixed 1 m grid. Controls are outside the missing area. For each project the two most widely separated complete 240 m squares inside the project and quad boundaries were selected on the northern USGS tile before comparing heights. Both sources were warped bilinearly to the same 3 m analysis grid, using the interior USGS minimum as a common datum. Differences are state minus USGS. Both independent controls must stay within ±0.5 m on both measures and retain the 100 m sustained steep class.

| Project | Control | Vertical difference (m) | Return difference (m) | Steep class |
|---|---:|---:|---:|---|
| Deer Lodge | 1 | +0.0244140625 | −1.17431640625 | unchanged |
| Deer Lodge | 2 | +0.0380859375 | +11.519775390625 | unchanged |
| Powell | 1 | +0.068359375 | −0.38330078125 | unchanged |
| Powell | 2 | −0.106201171875 | +0.935302734375 | unchanged |

All 86 USGS point clouds are MT_Statewide_Phase6_D24, published 2026-12-22. MSL lists that project as in progress without a DEM download. None matches the native DEM project. PDAL 2.10.2 was available but no eligible LAZ could be processed. The strict gate needs ≥99% coverage and every common control within 0.5 m. No fill, route verdict, terrain pass or lead handoff. The cadastral screen found no match. IRS EO and OpenSkiMap checks remain required before any terrain pass.

[Exact sets, native pixel hashes, controls and product URLs](deerlodge.json) · [Requests, range offsets, metered bytes and free disk before and after](sources.json). Negative offsets count from the ZIP end. Parcel and land requests use the shared meter’s conservative 16 KiB reservations. The run reserved 1,675,496,452 bytes against 2 GiB. Minimum logged free space was 37.94 GiB.

## Survey closure and ranking

[MT-O19](closure.json) remains under boundary review. The [handoff](handoff.json) covers only the original triple's survey question. All eight whole-lot alternatives failed. The trimmed footprint is survey-only and requires a lot-line adjustment.

[All 18 Montana rows](sites.json) lack an R0 floor. Seventeen have fewer than six stations. Bitterroot has six but r² is 0.20977347082644804 against 0.4 required. Both earlier Bitterroot exact sets failed. Return is context only. Supported vertical and capacity remain unknown. No new mosaics for these rows. No changes to claims, scoring or tiers.

## Replay

Use the existing cached R0 inputs and shared PDAL environment. Live inventory changes require a new audit. Run in a fresh ignored scratch directory with room for the ranges and decoded rasters above the 5 GiB reserve.

```sh
mkdir -p .west/r61
node scripts/rank_mt61.cjs > .west/r61/ranks
python scripts/snowrecon_rank_mt61.py inventory products footprint quality native controls state compare_state state_coverage lpc floors triage publish
node scripts/rank_mt61.cjs --verify
python -m pytest -q tests/test_rank_mt61.py tests/test_rank_mt59.py tests/test_rank_mt53.py tests/test_snowrecon_sweetgrass.py tests/test_rule10_us34.py tests/test_exposure.py
node tests/rank_mt59_madison.cjs
node tests/rank_mt61_browser.cjs
```
