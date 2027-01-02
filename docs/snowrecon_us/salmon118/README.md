# Idaho desk review and named peaks · 1 January 2027

## Elko

The assessor returned 404 for robots.txt. The landing page displayed “Disclaimers” with links labelled “Policy Center” and “Privacy”. Both linked documents returned HTTP 403 once each. No policy text was readable to quote. The linked policies could not be verified, so all 58 corners remain unverified. Zero parcel requests. No evidence of a prohibition is inferred from the 404. The first four records in sources.json give the permission check in URL order. Requests were sequential, at least ten seconds apart. No assessor automation is scheduled.

## Idaho

- Salmon-Challis uses all 40 S2 traces from id95, including all 14 Lemhi traces. The archived EPSG 5070 traces are transformed to WGS84. Proxy drop times the gate74 calibration median gives the ranking estimate. The p90 estimate uses the same proxy. Neither measures a return. In the Custer options, edges use zero-based positions within a layout and metres of positive same-record contact. Retained groups must also agree in the prior record index. A single lot needs no connecting edge. No address-based grouping or mask exclusion.
- The ten highest ranked traces with a prior recorded match were checked at the USGS National Map products API, dataset Digital Elevation Model (DEM) 1 meter, using trace bounding boxes. Product totals in rank order were 2, 2, 3, 3, 1, 1, 1, 2, 3 and 3. These totals can include overlapping products. Valid cells remain unknown without complete lot outlines and native grids. The old traces cannot substitute for a permitted footprint. Of the 40 traces, 18 lack verified identity, 3 cross records, 18 lack the full replay cache and one lacks a floor.
- Payette covers the 169 Washington County footprints from payette/index, with one to three lots. Internal boundary lengths use EPSG 32611. Adjacent line counts describe the archived linework, not distinct parcel counts. These shapes allow whole-footprint GHCN fits but lack recorded identities. The 154 near misses and 15 unavailable floors are retained in descending historical return order, separately from Salmon. The best archived screen is 140.09575176571457 m. No new S2 grid inferred.
- forest.json reconciles 562 prior inventory blocks in six counties against 126 archived layout records from id102 and id105. These counts can overlap the mapped records. Missing original parcel exports prevent a new public-overlap calculation. Only the Blaine rank 10 archive window is mapped as a window. Its prior 106.212646484375 m return and 470026 valid cells are historical. No parcel outlines were reconstructed from a window. No Valley or Boise / West Mountains queue.
- No new native measurements, candidates, leads or discretion. Land control, improvements, high value, access, restrictions, conservation and sale status remain unknown. A guide permit alone does not establish land control. A start below the floor cannot receive discretion. No changes to shared gates, workflows or frozen packages.

## Peaks

The 41 entries cover the provenance115 ledger, five further report-ready layouts, the 14 gate74d reported rows and the rejected Yellowstone Club pick. These are records, not a count of unique properties. The Sweet Grass pick is already in the ledger. The viewer opens the search origin. Route endpoints and return heads are identified separately from the 16 centre-only origins where the true high point and its bearing are unknown.

Search the USGS DomesticNames state extracts (MT, ID, WY, WA, UT and NV) for Summit features within 10000 m. WGS84 inverse geodesics give the nearest point and clockwise bearing. Elevations are USGS EPQS samples in metres at GNIS coordinates. Sight samples the cached USGS 1/3 arc-second DEM at intervals of at most 10 m from 2 m above the origin to summit ground. No curvature, trees or snow correction. Six possible sightlines, 14 obstructed and 21 unknown. Proximity alone does not establish a view or a summit on the property. An obstructed result leaves the overlooking summit unresolved.

Commons name searches returned service errors or rate limits except Cleveland Mountain, where maps and an altered image were rejected. A supplemental Openverse exact-name search ended at its first 429. No image bytes were fetched. Only the credited Elk Mountain, Wyoming aerial could be matched confidently. The source page and CC BY 2.0 link are in peaks.json. No public photo found means no suitable match in the successfully searched metadata, including namesakes and views taken from rather than of the summit. Interrupted searches remain unknown. No generated images or private-property photographs.

## Verification

Run from the repository root with the project Python environment and Playwright installed. Offline tests replay the cached geometry, fit and ranking, verify the published source observations and check all viewer targets. Live services are not required. Rebuilding from a fresh metadata collection uses snowrecon_salmon118.publish() with the marked scratch inputs, then snowrecon_dossiers.build_us() and node scripts/dossier_targets.mjs. The raw metadata scratch is intentionally removed. The two pages are installed individually. No full installer needed.

    env -u PYTHONPATH python -m pytest -q tests/test_lane118.py tests/test_dossier_privacy.py tests/test_elko117.py
    node tests/lane118_browser.cjs
    node tests/snowrecon_dossiers.mjs

The cached S2 / S2-P calibration matched data/s2p90/control.json. Sweet Grass retains the 2236.420707153126 m floor, 482.558837890625 m return and 804.4054647218741 m vertical with steep review. Yellowstone Club remains excluded. The request log gives free bytes before metadata calls. Disk readings reflect concurrent activity. No native tile downloads.
