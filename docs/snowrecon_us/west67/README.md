# Western follow-up, 31 December 2026

This is a read-only supplement to Plot Swipe. No new leads, tier changes, claims or scoring changes. The 35 ranks come from the b9b95575 replay. Each site file records the exact lots, travel distances, snow fit and reasons for stopping. The other card closes the rank 151 comparison from #506 and #524.

## Weber

Single lot 230110005 is the fewest-lot terrain choice at 166.82421875 m of return and 6.045492900890252 days. Adding 230110010 gains 1.7096100576787654 days with unchanged road reach. Independent county parcel unions for all three layouts reproduce the same 20-station floor of 2180.0187981481513 m, so the earlier 1 m measurements stand. All three lots retain conflicting building indicators (state 1, county 0, mapped footprint 0 m²). Two have high-value warnings. Weber zoning had no intersection and Rich showed FR-40 on the trimmed footprint. Official boundaries and affiliation remain unresolved. The questions in handoff.json are unsent.

## Snow and operating terrain

R0 uses the centroid of each exact parcel union, at least six stations and R² ≥ 0.4. No parent floor substitutes for a layout fit. All five Utah sites and 29 of the other 30 new sites lack a qualifying fit. Wasatch 426 has 26 stations and R² 0.39868276924190077. The county map timed out again on its single retry. The three adjoining pairs of ranked sites were also tested as unions in clusters.json.

Lewis 404 has 10 stations and R² 0.37552683242373375. The separate native 1 m coverage check found 0 of 2,541,871 cells in Central Wildfire and 2,310,305 in Western South. No terrain result was inferred.

OpenSkiMap operating areas and buffered runs and lifts trigger review but cannot establish clearance. The site files distinguish public parcel and county evidence from IRS exempt organization checks. Missing records and incomplete affiliation evidence remain unresolved. Comparisons use identity fields only in memory.

## Klickitat 439

The neighbour ledger covers 67 keys and 11 same-record parcels. A multipart parcel could not form a connected union and remains in the ledger. The 24 connected layouts have two distinct R0 results.

| Stations | R² | Floor (m) |
| --- | --- | --- |
| 9 | 0.4131400996751796 | 1064.2306390942638 |
| 10 | 0.4855402884801592 | 1123.0617818994874 |

Four layouts require boundary review, including the ranked pair. Lot 04112700000900 reaches 10.090032520681254 m into PAD-US and 10.727594430881272 m into SMA. Strips at most 5 m deep were trimmed per lot and source. The WA fee copy of PAD-US 4 supplied the fallback after a service rate limit.

Four USGS WA_FEMAHQ_2018_D18 1 m tiles supported 14 measurements. All missed the 150 m return gate, with a maximum of 65.74951171875 m. Six layouts remain pending even under optimistic same-project point-cloud coverage. Their individual missing-cell bounds include a 10 m envelope buffer. No cross-project substitution or unvalidated fill was used.

## Verification

Run `node scripts/snowrecon_west67.cjs` with the frozen commit available, `python -m pytest -q tests/test_west67.py` and `node tests/west67_browser.cjs` with Playwright and Chrome. The browser check covers 390 and 1280 px. The Python collector uses a fresh SNOW_NEIGHBOUR_WORK directory and the shared station and geospatial caches. The publish step reads the acquisition results. run.json records source hashes, 750,349,739 bytes charged against 2 GiB and a minimum sampled 13,629,161,472 bytes free.
