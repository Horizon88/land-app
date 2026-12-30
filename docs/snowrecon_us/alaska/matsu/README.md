# Mat-Su road and terrain screen

[Open Alaska in Plot Swipe](../../../index.html#snowrecon-alaska) and select **Rejected examples only**. Six examples show the longest returns among groups with no shared parcel IDs, selected greedily. All six failed a measured terrain gate. No Mat-Su site passed or qualified for discretion.

## Coverage and limits

The [first publication](https://github.com/Horizon88/land-app/blob/bfb279ac13fc1b8a32aea9005d1f75d305778548/docs/snowrecon_us/alaska/matsu_cells.json) preceded the first parcel request. In 44 Alaska Albers cells intersecting the road corridor, 19 contained at least one kilometre square with 150 m of relief inside the borough and within 1 km of a TIGER road. All 35,386,730 road-buffer pixels had a terrain measurement. The 509 qualifying squares define the search area. A slope spanning two squares may fall below the cutoff in each. Winter access is unknown.

The current borough cadastral endpoint timed out repeatedly. The borough's public ArcGIS Parcel Viewer layer is dated **16 September 2022**. Boundaries, P_IDs and GENOWN classes describe that snapshot. Acreage comes from projected polygon area. Per-cell counts can overlap. The 2,608 features in the combined result are unique by service object ID.

The management check conservatively vetoes a whole lot on any interior overlap with restricted or public land, including potential slivers between differently dated maps. The public count includes these conflicts. Unknown classes need full BLM private coverage. A Native corporation lot may participate only alongside a private lot. Two records lacked usable parcel IDs. Fifteen more lots contained no 10 m pixel centre.

The search tested 410 singles and 410 unique assemblies, using high-point growth to five parcels and improving return crossings to eight. Shared edges must span at least 20 m. The search is heuristic. Of 820 groups, 83 consisted entirely of Native corporation land and 547 more fell below the shared relief prefilter. The remaining 190 went through R0. The first failed gate was the intermediate return for 168 and sustained steep terrain for 22.

AK-0 did not validate Southcentral. No selected cell centre or routed group centroid had a qualifying fit. Above-floor terrain and capacity consequently remain unknown. The search used full terrain to check for independent failures. No assumed snow elevation was substituted.

## Replay

Run `python scripts/snowrecon_ak_matsu.py mask` before `python scripts/snowrecon_ak_matsu.py screen`. The screen uses the pinned AK-0 extract by default. Supply `screen --fit /path/to/checkout/data/snowrecon_us_ak_snowfit.json` to replay a committed regional result with the same schema. Reuse the same local cache for a fit-only rerun. Live service revisions may change the results of a fresh download.

The initial disk check recorded 16,534,491,136 free bytes. After the final replay 12,827,951,104 bytes were free and scratch files totalled 268,561,351 bytes. The guard stops below 5 GiB free or before exceeding 1.5 GiB of scratch. Remote IfSAR windows were read individually and discarded after sampling. No disk exhaustion occurred.
