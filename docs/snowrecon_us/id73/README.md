# Northern Idaho return corridors · 20.73

**Northern Idaho · [SEARCH-GATE-2, partial coverage](../id74/index.html).** The R0 mask excluded the Sweet Grass benchmark. These measurements apply only to the six layouts tested.

Six native lidar layouts fell short. The best three-lot return and the four-lot reserve both reach 143.494384765625 m. The 6.505615234375 m deficit exceeds the 5 m discretion band. Claims, tiers and scoring are unchanged. The [phone report](index.html) opens without loading the large [terrain layer](corridors.geojson).

## Calibration before land

[Calibration](calibration.json) compares the measured 1 m return with the longest coarse return at the same floor and footprint before requiring an upper section. Four Idaho ratios range from 0.4863680668100838 to 0.8989389792472814. These ratios are diagnostics only.

The Sweet Grass control uses all three lots. The 10 m maximum is 465.86572265625 m. The qualified 405.627197265625 m corridor intersects the historic 482.558837890625 m lidar path. Its upper section rises 56.979248046875 m within a 282.84271240234375 m climbing path. Recovery here means spatial intersection and qualification, not equality of measurements at different resolutions.

## Terrain shortlist

The #551 [mask](../us70/mask.geojson) and [fits](../us70/nodes.json) supply 11,593 qualifying 2 km cells in EPSG:5070. Each cell uses its nearest centre's floor. USGS 1/3″ COG overviews provide a buffered read envelope using 100 m relief and elevation 80 m above floor in a 31-pixel window, dilated with a 7-pixel filter. Only intersecting native blocks are read. The overview filter can miss narrow features. The search makes no exhaustion claim outside those windows.

The directed D8 traversal uses 10 m cells, 10 km patches and 3 km halos. Both endpoints and the descending link must be in the 15–25° band. Cells below their floor and diagonal corner cuts are excluded. The start must have 150 m relief in a 2 km square. A climbing path of at most 500 m, including its approach, must contain a continuous 25–45° section gaining at least 50 m. The upper coordinates are section endpoints in EPSG:5070. Steep share counts slopes above 35° at or above the start elevation within 500 m. The GeoJSON lines run downhill in longitude and latitude.

Each start retains its lowest reachable base. Branches sharing a base collapse to the greatest drop, breaking ties by upper gain. Of 6,994 distinct bottoms, 39 lines within earlier ledger footprints carry citations. The other lines were ranked before requesting parcels. Only the top 40 received land checks. A return on open terrain can cross unrelated lots.

## Parcel and lidar evidence

[Evidence](index.json) retains parcel-service URLs, layer cuts, ring comparisons, travel distances and route references. Of 40 corridors, 27 lie wholly on mapped public land with no private candidate. Eleven fail the half-length, base or boundary tests. A parcel-layer conflict is retained separately from a public-only result.

* Rank 22 has 406.5003662109375 m on open terrain. The upper lot overlaps IDL by 5.445812001123687 m depth, despite PAD-US showing 4.760691017230534 m. Its record differs from the base. The base alone lacks direct forest contact and its surrounding non-forest component reaches the 10 km window edge. The earlier singleton returned 94.85498046875 m. We tested connected same-record alternatives reaching forest on all three layers via adjoining lots. These are assembly comparisons only. The additional ring supplied a fourth parcel. The pair without any confirmed forest contact remains unmeasured.
* Rank 33 has 391.388427734375 m on open terrain. The Benewah base covers 83.98470735898641 m of the line. Its IDL intersection is 2.561009827510971 m² at 0.0043611049923877885 m depth. All public strips were subtracted, including narrow fragments within 5 m of the boundary. The measured return is 114.848876953125 m. Both the cat route and return clear sustained steep terrain. The vertical and return deficits remain.

Record comparisons use county fields in memory. Block numbers are local. Kootenai reports gross value, with a flag at $1 million. Missing values and improvements remain unknown. Operating OpenSkiMap footprints and fallback runs/lifts can exclude, never clear affiliation. No layout reached full affiliation or rule 7 review. The handoff is empty.

Each fit uses the original parcel union before clipping. The layouts select the same six stations. USGS native 1 m windows supply the 3 m route grid and 1 m exposure analysis. Each measured layout includes its own high corner, road gap, capacity, steep share, sustained section and mapped routes. Distances are in km.

## Replay

Use a fresh empty SNOW_NEIGHBOUR_WORK directory, a C++17 compiler, the #551 shared snow, travel, PAD-US, OpenSkiMap and calibration tile caches, and the project geospatial Python environment. Run `python scripts/snowrecon_id73.py`. The second-ring follow-up is specific to the recorded Kootenai candidates. Live service updates may require rechecking that selection. [Transfer and free space](meter.json) include the exploratory windows and repeat measurements. Offline checks are `python -m pytest -q tests/test_id73.py` and `node tests/id73_browser.cjs`.
