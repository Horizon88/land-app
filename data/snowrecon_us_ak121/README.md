# Montana return recheck and Alaska point clouds · 2027-01-02

No new lead. The two Montana triples are floor-sensitive with no route floor. Alaska remains unresolved. No score, tier, station requirement, workflow, photo or viewer change.

## One Montana return, two layouts

The [fresh DNRC query](ring.json) matched all 37 directed contacts within 5 m across four lots, including 18 distinct outside parcels. No additions or omissions against #765. The new in-memory comparison confirmed the same recorded group on the four lots. Only connected same-group edges count. Rebuilding one to three lots around the return parcel 18049628101010000 gave the [same 14 sets](blocks.json) as corners104. Twelve have five stations on their full footprints. The two triples below reach six only when lot 20 is included. No further Montana ranks were opened.

[Rule 10](operating.json) compared the four lots to the cached operating ski-area index, five control parcels, and the cadastral parcels at both operating points within 20 km. The points are 16,755.705 m and 18,815.841 m away. Both returned a complete comparison. Neither name nor mailing address matched. Neither point supplies a boundary. The four parcels lack subdivision, built and high-value flags. Parent companies, land held through development entities and actual club extents remain unresolved. The [diligence record](diligence.json) carries the same day's #765 class, easement, sale and winter-service checks. Deed, exchange, winter access and sale status remain unknown.

For the [native replay](replay.json), every public overlap in #765 remained within both 5 m limits. Union centroids from the retained polygons reproduced the archived fits exactly. The raw windows had been cleaned after #765. Bounded reads from the same Phase 4 USGS tile reproduced the cached identity, route, stop and exposure results. No differing pixels. The PR links to the existing phone-tested Plot Swipe cards. The first six digits of the lot IDs below are 180496.

| Lots by following two digits | Return m | Vertical m | Days | Over 35° | Longest steep m |
|---|---:|---:|---:|---:|---:|
| 20 + 21 + 28 | 150.232666 | unknown | unknown | 1.234638% | 132 |
| 20 + 28 + 29 | 150.232666 | unknown | unknown | 1.049053% | 132 |

Lot 28 carries all 423.443292 m of the route and has five stations. The sixth is 60.857027 km away. Adding lot 20 shifts the original pair centers by 685.825860 m and 690.958600 m. The resulting 2195.799866 m floor, stop clearance, vertical and days are sensitivity calculations only. The 814.057445 m road distance remains geometric. No route floor or discretion. Both cat and return lines avoid sustained steepness, with 10,694 m² of overhead exposure reaching 39.942° and 145.408 m of drop. Each record includes all seven travel distances in km.

## Alaska · bounded #463 probe

[Kenai](kenai.json) is carried forward without new requests. Tile 002614 supported 5 of 14 centers and 2,835 of 6,174 samples. There were no independent or aligned control pairs. Tile 002603 hit repeated HTTP 429 before measurement. Its support and error are unknown.

[Product checklist](catalog.json) uses the two saved AK64 centroids in each area and the exact #742 envelopes. The 1 m TNM query returned zero products in both. The USGS Original Product Resolution project indexes separately identified matching native files for all 12 LAZ products. The XML specifications describe class 2 ground. Nominal pulse spacing alone cannot establish ground support.

| Area | LPC records | Native matches | Grid | Nominal spacing | Center hits | Archived station check |
|---|---:|---:|---|---|---:|---|
| Mat-Su | 6 | 6 | 3 US survey feet | 0.71 m | 1 | both n=0 |
| Anchorage | 6 | 6 | 1 m | ≤0.70 m | 2 | both n=7, r² 0.33872380773015465 |

Three tiles contained an archived center in their catalog bounds. The northern Mat-Su center fell outside all six bounds. The nine other products remain catalog-only. For Anchorage 63536773 the USGS raster has 2,601 valid cells in the 51 × 51 window. NOAA 8431 also covers the two Anchorage centers on a 3 US survey foot grid. These are potential controls only.

The point-cloud host returned 25,165,824 of 73,938,323 bytes for 63536773 before HTTP 429. The one retry after 134 seconds also returned 429. Stopped the host, discarded the partial file and left 63526771 and 6VVP00456 unrequested. Zero complete point clouds. Ground counts, paired errors and aligned errors are unknown. No solver or lead. No statewide negative conclusion.

A #463 check requires class 2 ground within 1 m of each of 14 centers, inverse-square interpolation without extrapolation, nonempty comparisons to native cells and a second native-center comparison, all absolute errors ≤0.5 m. No sampled grid may confer a terrain pass.

## Verification

Run tests/test_ak121.py with pytest for the offline evidence checks and tests/pilot120_browser.cjs with Node for the existing cards. The acquisition functions in scripts/snowrecon_ak121.py are separate from the offline tests. Do not retry the rate-limited host during this run. [Meter](disk.jsonl) totals 64,510,781 Montana bytes and 38,494,259 Alaska bytes under one 1 GiB cap. The two cleanup stages removed 371,572,736 allocated bytes. Shared inputs were preserved. The known global dossier failure on docs/snowrecon_b71_r16.html remains outside this lane.
