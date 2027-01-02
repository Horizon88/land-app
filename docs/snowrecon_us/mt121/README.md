# Montana station recovery · 2 January 2027

The archived five-lot FSE-19 comparison returned 175.6771240234375 m. Its retained union places station 929:MT:SNTL at 60.0582553011133 km, 58.2553011133 m beyond the limit. Five stations give r² 0.5890429684563188 and no floor. The archive also shows 99.99534932766059% easement overlap. The historical route, area and easement figures in the first record describe the earlier footprint. All 20 additional FSE-19 records remained at five stations.

## Selection and evidence

The source is the missing geometry subset of the Montana ledger at 576c349d. The separate five-lot comparison comes first. The remaining 412 sets cover 1,027 comparisons, ordered by strongest original P90 or archived return, then nearest sixth station. No rank search or regional mask was applied.

* Anonymous Montana DNRC cadastral queries returned 9 FSE and 159 extension parcel outlines by county and parcel ID. Each used the same export precision. The public-land check used PAD-US fee, TIGER tribal, Montana state and BLM SMA layers. The initial FSE SMA response hit the byte cap, so object IDs and complete individual geometries supplied the final check. The per-source width and depth rule trimmed two extension lots. All extension sets retained positive shared edges.
* The polygons file holds retained EPSG 5070 WKB and per-source checks. Each centroid is taken after union and transformation to WGS84. Each fit uses the 60 km station inventory. Of 344 failed fits, 250 had five stations, 84 had four, five had three and five had six with r² 0.0483249511125164. The ledger groups failures other than five stations under the plan's r2_fail code. The reason and n distinguish insufficient samples from low correlation.
* Of 68 qualifying fits, 64 lacked a separate role for every added lot. Each comparison removes one added lot at a time. The role requires over 10 m improvement in the return estimate or bringing a road within 1 km. The four remaining sets improved the return estimate. None had a qualifying upper section across the full 10 m search. Their longest paths lacked 29.16754183472449 to 29.16851839722449 m above the floor. Zero layouts advanced to native lidar. No new pass, lead, discretion, ownership or access determination. Travel is straight-line distance in km.
* The two prior 180496 triples remain closed. Their upper rises were 5.333984375 and 5.302978515625 m. They fell 29.15924105347449 and 29.16851839722449 m short above the floor. The first uses 18049621201010000 from the source ledger. The plan's 18049621101010000 is absent from that triple. The Sweet Grass pair and trio retain steep review. Sweet Grass and Adams resort affiliation remains unresolved.
* Summit retries cover 39 prior unknown plots across 26 GNIS IDs. The prior Peakbagger and SummitPost 403 responses and Openverse wait were respected. NASA Images, USGS search and Commons returned two verified public-domain views. USDA NRCS Montana identifies Mount Cowen spire. G. Thomas identifies Lee Peak and Ruby Dome in the distance. The Lee Peak plot association remains unresolved. The other 37 remain unknown. The existing US card reads this supplement only for a matching unknown plot and GNIS ID.

## Replay

From the repository root with the project environment, the pinned ledger object and the shared station cache available, run

```sh
python scripts/snowrecon_mt121.py
python -m pytest -q tests/test_mt121.py tests/test_peaks120.py tests/test_dossier_privacy.py
node tests/mt121_browser.cjs
node tests/peaks120_browser.cjs
```

Replay uses retained polygons and requires no downloads. The acquisition functions in the same script are separate from replay. Requests include UTC epoch, status, byte charge and free disk. The browser check also ran with MT_THUMBS pointing to the two downloaded thumbnails before marked scratch cleanup. The repository-wide dossier sweep still stops at the existing Japan page snowrecon_b71_r16.html.
