# Western owner blocks and ranks 441–520

Checked 2026-12-31. **No new lead.** The [frozen ranking](ranking.json) selects 53 rows at b9b95575. Alaska 460, 484, 491 and 520 belong to the Alaska review. Rank 445 is the Monte Cristo follow-up in #430 and #435. No scoring, tier or claim edits.

## Owner blocks first

The [site records](sites.json) cite the exact original parcel sets and neighbour ledgers under owner-blocks/west. The fresh comparison uses public parcel geometry and compares available names and mailing tuples only in memory. Block numbers are local to each query.

* **451, Adams.** The [earlier Idaho audit](../snowrecon_us_lidar_id_south_nv.json) cites RP18N02E310001 alone. The [existing claim](../snowrecon_us_lidar_claims.json) is for RP18N02E290001 + RP18N02E310001 + RP18N02E320001. Neither covers this pair. Both original lots match in the county comparison. The 11-lot ledger gives seven eligible lots. The pair RP18N02E310001 + RP18N02E320001 has n=8, r² 0.8478071836052222 and floor 1698.5789190295598 m. It returns 90.325439453125 m. RP18N02E301801 + RP18N02E310001 improves the return to 108.8162841796875 m, still 41.1837158203125 m short. All 25 measured layouts fail. Another 35 four- or five-lot sets remain in reserve.
* **478, Pierce.** The [prior no-lidar finding](../snowrecon_us_lidar_blocks_wywaut.json) covers exactly 0616231000 + 0616241000. Twelve lots checked. Common ownership unknown. The pair has n=14, r² 0.8015432065715337 and floor 1220.8625022026367 m. The fresh TNM query found no native 1 m DEM. All 5232016 required cells are missing, including the 5 m buffer. The single lots lack all 2638815 and 2609418 cells respectively. All 57 point-cloud tiles belong to ARRA_WA_PIERCECO_2010. None of the nine wider DEM candidates matches that project. No qualifying paired control, so no PDAL fill or 10 m substitution.

## Floor and terrain checks

Twenty-three sites lack six GHCN USS stations within 60 km. Another 24 miss r² ≥ 0.4. Six qualify. The 102 exact layouts have separate centroid fits and travel distances. There are 33 measured failures, 26 missing lidar results, five boundary reviews and 38 larger reserves. No measured layout reaches discretion. The evidence includes both route checks, steep runs, terrain exposure, capacity, forest corners where available and signed gate margins.

| Klickitat rank | Lots checked | Layouts | Original footprint |
|---|---:|---:|---|
|446|20|14|Return 65.74951171875 m, short by 84.25048828125 m. The single 03110500000100 ties it.|
|449|18|13|572601 of 2017207 cells missing. At least 332336 remain missing even under optimistic fill.|
|483|27|9|1513836 of 1554018 missing. At least 1450028 remain missing.|
|496|24|3|1862656 of 1903629 missing. At least 1775358 remain missing.|

At 446, five sets include the multipart lot 04113300000300. It shares 406.61208267049966 m with 03110400000600 but exceeds the 5 m limit on PAD-US (7.283101922433229 m) and DNR managed land (8.400472166712028 m). Each source has its own area and depth in the ledger. Smaller strips are clipped before measurement. At 449, 483 and 496, even crediting every same-project cloud envelope plus 10 m with perfect coverage leaves more than 1% missing in every pending layout.

## Touching sites and resort checks

[Adjacency](adjacency.json) records all 594 same-state comparisons. Cross-state pairs were checked for disjointness. All 45 nonempty subsets of the three touching groups lack an R0 floor.

* 442 + 468 share 1615.664530926718 m. Union n=15, r² 0.0344127176588894.
* 444 + 499 share 3235.252374334713 m. Union n=5, r² 0.2337747184988307. Lots 13S30E00400 and 13S30E01700 match across the two sites.
* 457 + 458 overlap by 1864952.7942956693 m² to a depth of 560.7087282333913 m. Union n=9, r² 0.3164320262752586. They cannot be treated as four independent areas. Common ownership is unknown for both Washington groups.

All 23 sites within 20 km of operating terrain received a parcel review, as did all floored sites. **459 is not a lead: resort or club land.** Both 203143-3502 and 203159-4200 intersect mapped operating terrain at 0 m. The card sorts last. Ownership is unknown. OpenSkiMap cannot establish clearance. All other resort checks remain unresolved. IRS comparisons are incomplete where public fields are missing. Improvement flags apply to 13S30E00800, 241908100050, 241909200050 and 13S30E00300. Missing values do not establish vacant land. No new deed, easement, winter access or sale findings.

## Reproduction

[Sources](sources.json) includes request bytes, free disk readings, native tile hashes and operating map hashes. Shared tiles are charged once. The largest run used 747735363 bytes of 2147483648 allowed. Minimum recorded free space was 36290121728 bytes. Transient TNM 504 responses are retained alongside successful retries.

Run the offline checks from the repository root with SnowRecon's GIS and Playwright dependencies.

```sh
node tests/rank68_replay.cjs --check
python -m pytest -q tests/test_rank68.py
node tests/rank68_browser.cjs
```

The publisher uses staged acquisition files under INLAND_WORK. The acquisition functions in scripts/snowrecon_rank68.py use the #530 measurement path and local GHCN, TIGER, travel and operating map caches. The browser test checks all cards at 390 and 1280 px, including Keep, Pass and saved pins.
