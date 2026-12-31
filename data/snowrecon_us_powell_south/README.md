# Powell southern layouts

**Neither southern layout has a verified return.** The published parent returns 140.8406982421875 m, 9.1593017578125 m short of 150 m. The best measured extension, 28148609101010000 + 28148610101010000, returns 140.8438720703125 m, exactly equal to the parent on the comparison grid and 9.1561279296875 m short. Both misses exceed the 5 m discretion allowance.

The southern addition is 28148615201010000. Replaying the [eight-neighbour ledger](../snowrecon_us_exposure/finish.json) with parcel geometry alone reproduces both required masks, including the 5 m buffer. Each southern layout remains pending lidar. No new terrain metrics, route, exposure rating, owner assertion or lead is published.

| Layout | Required 1 m cells | Existing coverage | With USGS ground | With Deer Lodge before quality checks |
|---|---:|---:|---:|---:|
| Parent + south | 4,913,492 | 3,979,768 | 3,979,768 | 4,913,461 |
| Parent + west + south | 7,485,958 | 6,552,234 | 6,552,234 | 7,485,927 |

The two candidate columns are independent alternatives. Neither is admitted. The existing grid still lacks 933,724 cells in each layout.

## Source checks

The full EPSG:32612 route box falls in Montana quad 46112c5. TNM returned zero 1 m DEMs and five original MT_DNRCphase1_2018_C21 LAZ files. Shared PDAL 2.10.2 selected 501,243 class-2 returns inside the padded box. Horizontal reprojection retained international-foot heights, converted to metres with 0.3048. The 1 m grid uses inverse squared distance within 1 m, without extrapolation. It adds no missing cells. The comparison uses the Jefferson 2018 surface within the Powell route box.

Montana State Library lists three completed projects and Phase 6 QL2 in progress without a download. The earlier mosaic used Powell and Jefferson. The same quad archive includes a third native hydro-flattened DEM from Deer Lodge 2019. All three lossless COG conversions match the original pixels, nodata, transform and CRS. The separate Deer Lodge project mosaic contains a 7,340,880,486-byte compressed TIFF, outside the single-run budget.

## Strict controls

Every common cell must agree within 0.5 m on the analysis grid and at native centres. The sustained steep class must hold and coverage must reach 99%. Deer Lodge has two spatially disjoint controls against Powell, separated by a 100 m band around the route-box midpoint. The full seam also includes that band. The native-centre check resamples at the reference pixel centres and counts only finite pairs. All comparisons retained the steep class.

| Candidate | Grid misses / common | Maximum absolute error (m) | Native misses / common | Native maximum (m) |
|---|---:|---:|---:|---:|
| USGS ground | 1,350 / 286,667 | 1.1781594349463376 | 244 / 280,905 | 0.9442839062498933 |
| Deer Lodge west | 1 / 254 | 0.51953125 | 0 / 151 | 0.201171875 |
| Deer Lodge east | 0 / 761 | 0.490966796875 | 0 / 661 | 0.20263671875 |
| Deer Lodge full seam | 3 / 1,024 | 0.72900390625 | 0 / 814 | 0.20263671875 |

[Results](results.json) include the exact excluded #460 coverage parents, Jefferson, Lewis and Pierce north. Nevada's other pending parent lacks an R0 snow floor. No other site enters this lane.

[Source receipts](sources.json) record 571,041,799 bytes across 166 acquisitions, with at least 49,388,285,952 bytes free at acquisition checks. To replay, set POWELL_WORK to a fresh directory and run `python scripts/snowrecon_powell_south.py`. The original receipts include discovery queries and a mix of full and ranged LAZ transfers. Replay uses ranged LAZ reads. The card is in the Powell comparison in Plot Swipe.
