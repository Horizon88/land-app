# Washington ground lidar, v20.46

All three layouts remain pending. Required cells are cell centres inside the exact #446 layout plus 5 m on the pinned route grid in EPSG:32610. The 3 m masks reproduce the earlier counts. The table gives **lower bounds on missing 1 m cells**, counting every untested cell as covered. Even this optimistic calculation fails 99% coverage. No site was scored, promoted or removed.

| Layout | Missing at least | Required | Evidence |
| --- | ---: | ---: | --- |
| Lewis, two lots | 709,006 | 4,031,116 | Central Wildfire D22 partition 1 lies outside the route box. In partition 2 the eastern window alone proves the gap. |
| Pierce north, five lots | 10,059,493 | 10,067,059 | King County B21 partition 1 misses the box. Partition 2 EPT returned 404. Its sole TNM tile could touch at most 7,566 cells even allowing its entire projected envelope plus 5 m. |
| Pierce 0718201000 | 2,622,365 | 2,622,365 | Pierce A20 EPT lies outside the box and TNM returned no matching tile. This is the single representative lot. |

For Lewis the entire 1,161 × 1,600 m window was read at full EPT depth with a 5 m halo. PDAL 2.10.2 found no class 2 points. The 1 m inverse-distance grid (2 m radius) was empty. Counting boundary cells as potentially covered gives the conservative bound above. The bounds apply to these public same-project sources. Older surveys and 10 m terrain were excluded. No route or slope claim follows from missing data.

## Paired controls

Both controls use 240 × 240 m windows on native tiles, one within the Lewis layout and one elsewhere on the covered portion of the Pierce tile. Both surfaces were resampled bilinearly to 3 m. For terrain comparison use identical valid cells with a one-cell erosion for gradients, a common local datum at the native minimum, and the existing 15–25° route and sustained steep-run algorithms. These are calibration windows only. Full precision and coordinates are in [results.json](results.json).

| Project | Ground grid cells / 57,600 | Vertical difference (m) | Return difference (m) | Steep class | Result |
| --- | ---: | ---: | ---: | --- | --- |
| Central Wildfire | 57,075 | +0.1143798828125 | −12.07958984375 | unchanged | Return exceeds 0.5 m tolerance |
| Pierce A20 | 53,928 | +0.46343994140625 | +0.0484771728515625 | unchanged | Paired metrics agree but coverage is below 99% |

King partition 2 lacks a usable EPT endpoint for a paired control. Each neighbour ledger preserves all recorded adjacencies, including 6, 9 and 4 lots respectively outside the selected layouts and the incomplete Pierce north ring. No layout qualified for the subsequent block search. No new ownership queries, tiers, claims or changes to existing passes. Lewis evidence uses the #427 card ID and appears when that shard is installed.

## Replay

Use a fresh WA46_WORK directory, the shared PDAL installation and the #427 commit pinned by the #446 reader. Until the shared tooling manifest lands, copy UsaC's data/snowrecon_us_tooling.json to WA46_WORK/tooling. Run `python scripts/snowrecon_wa_lpc_pdal.py`. Keep at least 5 GiB free plus headroom for the local EPT mirror. The run stops for review if the coverage bound no longer proves a gap.

[sources.json](sources.json) accounts for 66,594,287 bytes, including exploratory native ranges, TNM indexes and the 404 response. Reconstruct node URLs from directory, slash, hyphen-joined node indices and file extension. The transfer guard sampled at least 5,436,502,016 bytes free. The live replay may use fewer bytes because it omits exploratory reads.
