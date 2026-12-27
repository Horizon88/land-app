# Run 68 · Hokkaido coverage and outline review

**0 additional verifications · 5 verified HB plots · 8 hand-off parcels.** [Coverage map](index.html) · [Input hashes and source URLs](../../../scripts/snowrecon_forest_dem.json)

## Source review

G空間情報センター returned 43 林野庁 records and no matching Hokkaido DEM. The cited press URL returned a missing page. Catalogue searches for laser, DEM, elevation, Hokkaido forestry and HRO identified two municipal matches in prefectural data. This is a search of indexed open products, not proof that other surveys do not exist.

|Hokkaido source|Scope|Resolution|Licence|Catalogue date|Pending overlaps|
|---|---|---|---|---|---|
|[r04jyouryugawa](https://www.geospatial.jp/ckan/dataset/2fd256fc-f5fc-4acd-820a-ad6d59abaa66/resource/4dc55135-6ca5-4e3a-8cb8-d544d30ac991/download/1mdem_raster.zip)|枝幸町|1 m|CC-BY|2023-04-12|0|
|[hokkaidolazerportal](https://www.geospatial.jp/ckan/dataset/f46889bd-d730-4ea5-95f0-90ff6e7964a7/resource/68847933-e692-4100-8b8f-490b3746ec69/download/hokkaidolasermap.geojson)|28 portal footprints|index|cc-zero|2020-10-31|0|
|[hokkaido-r01rinnairomouseibikeikaku](https://www.geospatial.jp/ckan/dataset/1f403fa5-a390-48e0-81e4-75f12d1f63ad/resource/3cb4ee20-a2ca-4be8-8890-43e05a3b00a3/download/_36_survey_plan_fig_2019-a-0397.kml)|18 forest road rings|index|CC-BY|2020-06-19|0|
|[h30jinjyakawasabou](https://www.geospatial.jp/ckan/dataset/c40adc88-8e66-4ccd-ac58-c0d0fa8b5899/resource/f130022c-d7cb-4aa4-adcf-9e8fbcf00fc2/download/1mdem_raster.zip)|伊達市|1 m|CC-BY|2022-07-21|0|

Dates are CKAN creation dates. Independent release dates and vertical reference were not confirmed. The 伊達市 rasters use EPSG 2453 and 枝幸町 uses JGD2011 XII (6680). Both listings say 2454. Neither the embedded nor the listed CRS yields an intersecting raster envelope. No heights or offsets were used. The vector indices also miss all 27 bounds and all 18 HB plots. Sources © Hokkaido via G空間情報センター. No raw rasters are distributed.

## Cross-check

Zero pairs. Median absolute differences cannot be calculated against the 3 m relief and 10 m return limits. Forestry acceptance stays false. The five current sites plus former HB-003 are listed for continuity. All other HB outlines also lack overlap.

|ID|GSI relief m|GSI return median m|Forestry relief / return|Absolute differences|
|---|---:|---:|---|---|
|HB-001|178.68|160.30|—|—|
|HB-003|187.14|182.70|—|—|
|HB-004|361.24|190.98|—|—|
|HB-005|188.80|166.72|—|—|
|HB-007|244.58|171.47|—|—|
|HB-008|232.38|159.52|—|—|

## Assembly decisions

Base numbers are the town-local Run 66 scan ordinals. Hectares come from the MOJ 2026 assembly replay in local UTM. Percentages count finite GSI elevation cells with centres inside the union, z17 for DEM1A and z15 for DEM5A/B/C. Hashes use the Run 67 tile digest including missing tiles. Four complete 5B/C surfaces are photogrammetric. None has complete laser 5A. Relief, return median and range, steep run, cat route and T-bar are unverified for every row. No promoted plots exist for 断面図 spot checks.

|Town|Base #|Base ha|Ski ha|1A %|5A %|5B %|5C %|Verdict|
|---|---:|---:|---:|---:|---:|---:|---:|---|
|蘭越町|72|4.5055|2.9905|96.4529|96.5145|0|0|Pending · partial|
|留寿都村|7|10.3792|12.3457|99.6355|0|0|0|Pending · partial|
|留寿都村|39|4.6712|3.7463|99.9671|0|0|0|Pending · partial|
|洞爺湖町|4|3.8833|10.4994|99.9775|0|0|0|Pending · partial|
|壮瞥町|64|9.1304|16.9951|99.8873|0|0|0|Pending · partial|
|伊達市|29|4.7252|2.4884|99.9386|0|100|0|Pending · partial|
|伊達市|83|4.2438|6.7986|99.5626|0|0|0|Pending · partial|
|伊達市|140|27.1911|31.1412|99.9733|0|0|0|Pending · partial|
|赤井川村|6|17.5779|47.5348|99.9981|0|0|0|Pending · partial|
|赤井川村|10|7.6247|6.6549|99.9649|0.8436|0|0|Pending · partial|
|赤井川村|30|27.6327|0.2374|99.9326|13.4911|0|0|Pending · partial|
|ニセコ町|12|12.5604|0.7256|99.1917|27.9926|0|0|Pending · partial|
|倶知安町|2|12.7673|0.1076|99.9697|0.4281|0|100|Pending · partial|
|倶知安町|33|15.3799|7.9568|99.7897|0|0|100|Pending · partial|
|倶知安町|35|6.071|18.1034|99.9962|0|0|98.1436|Pending · partial|
|倶知安町|39|15.3288|12.2428|98.06|0|0|94.4637|Pending · partial|
|京極町|1|16.9696|23.9273|99.9534|0|0|0|Pending · partial|
|京極町|3|10.6804|10.4145|99.9047|0|0|0|Pending · partial|
|共和町|7|7.6736|12.7188|100|0|0|0|Pending · empty diagnosis|
|共和町|27|17.7437|26.7114|97.5845|14.3383|0|0|Pending · partial|
|共和町|61|7.1286|5.1328|99.9758|0|0|0|Pending · partial|
|共和町|94|3.3145|1.3712|99.7434|0|0|0|Pending · partial|
|共和町|95|3.6193|1.6456|99.922|0|0|0|Pending · partial|
|小樽市|1|45.533|26.5062|99.8859|0|100|0|Pending · partial|
|幌加内町|25|3.0142|0.9057|0|0|0|0|Pending · absent|
|枝幸町|24|86.1183|27.3886|99.8429|99.8465|0|0|Pending · partial|
|枝幸町|57|3.427|4.0456|99.873|99.8922|0|0|Pending · partial|

## 蘭越町 · verify via registry

Separate from base 72. The Run 33 probe on 2026-12-27 found no DNS resolution, all 13 downloads unreachable and the maintenance notice present. For base 3, verify 道有林 on 名駒町 477-2, 477-1, 477-11 and 463-2 (20.37 ha base), plus 478-2 (1.23 ha ski-through only). No clearing, buildings or lifts on the latter. No clearance inferred for any lot. MOJ 2026 and DEM1A digests are in the manifest.

Full 1 m coverage, relief 305.11 m, natural return 91.97 m median (87.41–101.30, p25 90.17), steep median 59 m. Base-only graded paths give 198.27 and 197.69 m at 3 and 5 m. Run 66 cat route 1.939 km, lift 700.21 m. Registry confirmation alone cannot satisfy natural return or change grading and ski-through policy.

## Outline review

All five verified outlines equal the union of their pinned MOJ 2026 parcel geometries. There are no published ski-through plots. The older AMX 2024 comparison uses the existing spatial reconstruction (more than half of each tile feature inside). Percentages are symmetric difference divided by published area in local UTM. The last column is discrete boundary Hausdorff distance in metres.

|ID|Town|Lots|2024 vs 2026|2024 vs published|2026 vs published|Boundary m|
|---|---|---:|---:|---:|---:|---:|
|HB-001|伊達市|1|0.2767%|0.2767%|0.0000%|0.48|
|HB-004|伊達市|2|0.1707%|0.1707%|0.0000%|15.79|
|HB-005|壮瞥町|2|0.2183%|0.2183%|0.0000%|0.53|
|HB-007|壮瞥町|2|0.1935%|0.1935%|0.0000%|0.57|
|HB-008|壮瞥町|1|0.1566%|0.1566%|0.0000%|1.72|

HB-004 reconstructs as three pieces in AMX and one in XML. Both shapes cover each other within a 1 m buffer, so the internal seam inflates boundary distance. HB-008 has a 2024 edge outside the 1 m buffer. Use the 2026 outlines for lookup. This comparison cannot establish title.

Run `python3 scripts/snowrecon_forest_dem.py --probe` to repeat the catalogue, byte hash and footprint checks. Run `python3 scripts/snowrecon_batch.py --reverify --terrain-source rinya-laser` to check the empty acceptance set and reverify existing DEM1A plots. Enabling policy alone cannot introduce a source. New coverage requires a reviewed datum, paired evidence and publication checks before ingestion.
