# Lidar follow-up for the US lead review

[Open Gallatin in Plot Swipe](../../docs/index.html?plot=FSE-12-MT-E0EBF246D0D6F66C#snowrecon-fs-edge) · [Four inputs for the rule 6 review](rule6.json) · [Alternative measurements](alternatives.json) · [Meter and free disk](meter.json)

## Four current leads

| County | 1 m evidence | Cat route | Descent |
|---|---|---|---|
| Jefferson | Both USGS inventories returned zero products | Unknown | Unknown |
| Powell | Both USGS inventories returned zero products | Unknown | Unknown |
| Gallatin | 155.578857421875 m return | 1076.4549775709384 m, zero steep cells | 445.06601717798213 m, zero steep cells |
| Meagher | 183.8560791015625 m return | 2714.9028124669403 m, zero steep cells | 524.0954544295049 m, zero steep cells |

The original cat paths in Gallatin and Meagher each touched one cell above 35°. Neither cell was in a sustained run. The revised ascent excludes even isolated steep cells. Both revised routes are drawn on the original cards. Meagher's original 183.85595703125 m return differs slightly on the enlarged grid. Terrain evidence does not establish access rights, winter access or slope safety. Gallatin's easement warning still applies. Jefferson and Powell retain only their published 10 m screen. Their 1 m results are unknown.

The keyed rule 6 input file is for the separate verdict rerun. Published tiers, vote keys, claims, shared gates and Getting-there records are unchanged. Resort and club checks, including added lots, remain pending with another lane.

## Results

Of 591 prior gaps, 273 now have measurements. All 82 wider-window cases and all 191 King County cases were measured. This brings the #416 total to 516 of 834, with 318 still pending.

| Outcome | Layouts |
|---|---:|
| Terrain gates clear | 8 |
| Steep terrain review | 182 |
| Boundary review | 48 |
| Discretion | 1 |
| Fail | 34 |

Seven terrain clears overlap in the same Broadwater block. The eighth is a Utah adjacency comparison without verified common ownership. None is counted as a new site. The Broadwater pair 43169521302010000 + 43169527302020000 returns **149.7423095703125 m**, exactly **0.2576904296875 m** below 150 m. Every other gate clears, so this remains discretion. The ledger keeps the original ownership basis and seven Getting-there distances for every alternative.

## Selection and measurement

The [#416 retry file](https://github.com/Horizon88/land-app/blob/225f6e25c0370447c92b7e7c2af2784304c8c9aa/data/snowrecon_us_block_meagher/retries.json) had 243 measurements and 591 pending lot-set and floor combinations. The 15 outstanding ASM and Meagher combinations are the same keys. Each appears once with all parent IDs. The 16 Nevada shadow layouts without an R0 floor are separate and stop there, pending Edmund's decision.

The wider windows cover each entire group plus a margin, including any on-parcel route. USGS project COGs are read by range and mosaicked onto the existing 3 m routing grid. Each measured result requires finite elevations across the private footprint and its 5 m buffer. Public polygons are subtracted before routing. The ledger records the overlap area and maximum depth per lot. Wider or interior conflicts remain boundary review even when their remaining terrain clears.

The comparison uses each original R0 fit. The cat ascent and 15–25° descent are checked separately for containment and all touched sustained steep cells. A steep warning requires both routes clear. Missing routes remain explicit. A measured road gap of zero means a mapped road intersection, with no conclusion about legal access. These are overlapping terrain alternatives, not independent new leads.

## Non-COG check

The original Utah and Nevada project searches yielded no usable same-project COG replacement. The 1 m [ImageServer](https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage) control on 00-0002-2168 returned 180.32266649787744 m against #416's 166.97265625 m. That exceeds the 0.5 m tolerance. None of those 318 alternatives uses a substitute elevation source.

## Reproduction

Run `python scripts/snowrecon_lidar_complete.py` with the #416 commit available locally, cached TIGER 2025 road files and a fresh `LIDAR_COMPLETE_WORK` directory. Every meter is independent. The reservation list records bytes and free disk before each reservation. The catalog and failed King County attempts are retained in the run log. The wider western and split eastern windows overlap at the seam. Reproduction can omit the unsuccessful original east request. No shared elevation cache is modified.

The largest single reservation total was 236,569,952 bytes. The lowest recorded free space during reservations was 7,412,142,080 bytes. Each run stayed below 2 GiB and above the 5 GiB disk guard.
