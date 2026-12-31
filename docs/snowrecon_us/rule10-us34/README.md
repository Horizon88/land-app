# Resort and club checks for US #3 and #4

Both comparisons remain **unresolved**. The direct assessor screen found no resort or club class and no building recorded on any of nine lots. This leaves parent companies, development entities, operating status and private club membership unverified. Confirm operator affiliations against corporate and permit records before relying on either comparison. No new lead, layout, tier or claim is published.

The site record in [cards.js](cards.js) covers every listed lot, including Elko's two road alternatives. Each lot inherits its site's source URLs and query date (2026-12-30). The strictest lot determines the site outcome. The existing national screen uses `owner not checked` for an incomplete screen. A positive exclusion takes precedence and sorts last. The national files stay unchanged.

## Findings

- Deschutes had zero hits on the Destination Resort overlay and recorded subdivision layer. All five footprints intersect F1, three also intersect SM. Minimum distance to a mapped winter sports polygon was 13481.578429800418 m. The nearest approach to Black Butte Ranch was 17146.889844598078 m using only mapped residential relation 10414837. Flag the high assessment on 1710000000101 for review ($1,260,988). The two accounts for 1610000001011 are shown separately.
- Elko's minimum was 40345.07726041519 m, including both road alternatives. The [county planning](https://www.elkocountynv.net/departments/planning_and_zoning/index.php), [GIS](https://www.elkocountynv.net/departments/gis/index.php) and [parcel maps](https://www.elkocountynv.net/departments/assessor/parcel_maps.php) pages returned HTTP 403. Obtain the adopted zoning, master plan and recorded plat maps from county planning and the recorder. The assessor's OS land-line code on three parcels and absence of subdivision text do not establish zoning or plat status. No code was extracted for 7080117.
- No target had a neighbouring parcel under 2 ha within 500 m. Neither parcel service exposed improvement counts, so the improved share is unknown. A built-out resort subdivision requires both a recorded plat and a resort match. Density alone cannot establish that finding.

## Method and limits

Query Deschutes by TAXLOT and Nevada by APN and Elko County. Retrieve all parcel geometries intersecting the envelope of the footprints buffered by 510 m. Count other parcels by footprint distance up to 500 m, including adjoining lots. Intersect Deschutes zoning, destination zones and subdivision polygons with each lot. Measure in WGS84 UTM 10N (OR) or 11N (NV). Direct assessor fields are screened in memory for resort and club terms. Only the class and nonpersonal evidence survive. The Elko valuation is the 2026 net assessment. A zero structure count or building value does not prove vacant land.

The [USFS EDW service](https://apps.fs.usda.gov/arcx/rest/services/EDW/EDW_SpecialUses_01/MapServer?f=pjson) timed out. Use `osm_only` until the current permit polygons and active operations can be checked. Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL, Geofabrik state extracts dated 2026-12-29. Distances are to mapped winter sports polygons within each state, with ≤5 m counted as touching. Separate site=piste member lines (68/68 Oregon, 31/31 Nevada) are never treated as permit polygons. No intersecting club, resort, golf or residential polygon was found. Two invalid Nevada residential ways (545128150 and 910361292) could not be assembled and were in western Nevada outside the Elko search area.

## Rebuild

With a fresh RULE10_WORK directory, run `python scripts/snowrecon_rule10_us34.py collect OR`, then `collect NV`, then `publish`. The extracts are pinned. Live assessor and county results can change. Recheck unavailable sources before reusing the dated fallback. Run the focused Python and Node tests and `node tests/rule10_us34_browser.cjs`.

Disk log in KiB free from df -k, start 7,093,912, before extract cleanup 5,291,648, after tests 6,732,752. Metered downloads 383,356,289 bytes plus a 64 MiB allowance for preliminary discovery outside the meter, below 2 GiB. Only lane scratch was removed.
