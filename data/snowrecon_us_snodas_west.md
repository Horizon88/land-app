# Oregon, Washington and Nevada snow comparison

Keep R0 for now. This diagnostic compares two different periods. The station target counts snow depth of at least 50 cm over the whole July–June year. The SNODAS experiment applies 113.24 days to December–March alone, leaving only about eight days below that threshold in a typical winter. SNODAS also assimilates observations. It cannot provide a fully independent test of the stations.

Of 89 in-state cells with an R0 estimate, 15 had a SNODAS crossing within the elevations sampled. Their mean difference (SNODAS minus R0) was +443 m and their RMSE was 485 m. Another 59 crossings required extrapolation. Nearly flat slopes produced some physically impossible heights. The [full report](snowrecon_us_snodas_truth_west.json) retains those values for audit and separates the two calibration summaries. The remaining 15 had no usable positive slope. Eleven grid centres outside the three states are excluded from calibration.

Neither Wallowa location had a positive SNODAS crossing. R2 alone left 150 m on one of 16 high-country lots and two of 25 lake-upland lots. Steens, the Grant/Baker foothills and the Elkhorn crest all required extrapolation. Every Nevada window required extrapolation except Toiyabe North, which had no crossing. A zero computed against an extrapolated floor is inconclusive.

The 17 Washington configurations in the original R2 comparison represent 11 distinct sites, plus one in Oregon. Fourteen of these 18 configurations had crossings inside the sampled elevation range. None had a single constituent lot retaining 150 m under those crossings. A connected assembly can have more vertical than any of its individual lots. This is a lot count, not an assembly test.

## Reproduction

- The [negative controls](snowrecon_us_negative_controls.json) cover 11 town stations in six states. The OSM query ledger records the two lifecycle tags checked. No matching ways were returned. The sample was selected for low snow. Some stations also enter R2, so these controls cannot estimate a population false-positive rate.
- Run `python scripts/snowrecon_negative_controls.py /path/to/scratch` with an empty scratch directory. Overpass and NOAA are live sources. Exact snapshots can change.
- Run `python scripts/snowrecon_snodas.py` once for both lanes. The western runner uses the ten aggregate winters ending 2017–2026, without storing daily rasters. Use the original ID-and-geometry Washington caches in `~/.cache/snowrecon/us/{pnw-sweep,or-gaps}`, the TIGER county cache, and fresh `snodas-west` scratch. Run `python scripts/snowrecon_snodas_truth_west.py`.
- The Oregon sample uses the Eastern Oregon deck and the Elkhorn crest sweep card. Nevada uses the Nevada deck. Calibration parcel samples use the Pacific Northwest sweep and its first two assembly waves. The shadow comparison uses the published #225 parcel sets. The local snow fit uses 5 km around each reference point. Transferring that estimate across a larger area adds uncertainty beyond the reported statistical standard error.
- Run `python -m pytest -q tests/test_snowrecon_snodas_west.py` offline to replay the fits from station means and aggregated pixel counts and verify the lot counts, calibration and unchanged deck inputs.
