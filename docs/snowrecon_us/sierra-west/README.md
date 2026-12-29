# Sierra West · California

[Open the result in Plot Swipe](../../index.html#snowrecon-sierra-west)

Nine of twelve 0.32° by 0.40° cells had a qualifying CA/NV fit. Three unverified cells were skipped. The grid is clipped to the five target counties and excludes the Carson and Truckee windows. At the 150 m threshold above the fitted floor, 4,203,707 USGS 3DEP cells qualified. Removing PAD-US non-private fee land and TIGER tribal areas left 10,723 cells. See [fits](fits.json), [packed mask metadata](mask.json) and [results](report.json).

Three California polygon queries returned 2, 11 and 2 records, matching their count and ID requests. Ten intersected non-private fee land, two lacked usable APNs and one failed the geometry or study-boundary filter. The two remaining parcels share no boundary. Neither reached 150 m of vertical. Alpine 002090022000 measured 42.492431640625 m and Amador 026020046000 measured 67.31884765625 m. No pass, discretion or near sites. This is a terrain and mapped land screen. Title, access and winter road conditions remain unresolved.

## Bitterroot

[The original diagnostics](https://github.com/Horizon88/land-app/pull/199), [R2 shadow evidence](https://github.com/Horizon88/land-app/pull/226) and [the calibration follow-up](https://github.com/Horizon88/land-app/pull/235) support keeping R0 as the only gating fit. The five Ward and Bear Creek cards lack an R0 floor. Their R1 floors span 1,989.4–2,048.4 m and R2 floors span 1,622.2–1,623.2 m. Neither diagnostic yields 150 m of vertical. Across all 117 published Bitterroot rows, 92 lack a verified floor and cannot pass or receive discretion. The other 25 have a fitted floor and fail at least one gate. No tier changes.

## Reproduction

Run `python scripts/snowrecon_sierra_west.py` for the fit table, then use the same command with `build` for the complete run. Reuse the Truckee PAD-US California and TIGER AIANNH inputs and the US county archive. The scanner uses one staged elevation tile at a time and removes temporary rasters. The largest recorded scratch footprint was 476,240,835 bytes. The source archives and packed masks remain intact.
