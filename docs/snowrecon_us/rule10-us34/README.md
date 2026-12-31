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

## Follow-up on 2026-12-31

Both sites remain **unresolved**. The following checks apply to every lot in the indicated state. They supplement the December 30 direct assessor screen. The three Elko footprint hits supersede any inference of vacancy from the earlier building-value check.

### Affiliation and operations

The pinned state extracts furnished 16 distinct Oregon and 3 Nevada candidate strings from named winter-sports, resort, club and mapped community polygons within 100 km of the parcel union, using name, operator and brand tags. No exact normalized match to the nine lots' direct records surfaced. These counts describe map strings, not a verified census of operators. A map-name match alone requires investigation. No negative affiliation finding is possible from this partial list.

- [Oregon SOS](https://egov.sos.state.or.us/br/pkg_web_name_srch_inq.login) returned a CAPTCHA. [Nevada SOS](https://esos.nv.gov/EntitySearch/OnlineEntitySearch) returned a security challenge. No challenge was bypassed. Both results are **not checked**.
- Manual checks for each state include the recorded entities on the listed lots (both accounts for 1610000001011), local ski operators, private clubs, resort developers, and their parents. Verify active permits and state licensing where available. For foreign registrations repeat in the home state. Compare actual entity and parent names, complete principal and mailing addresses including units, and managers or officers that are themselves operators. A shared registered agent alone is insufficient. Retain only the match class. The existing club benchmark regression uses the public confirmed exclusion as input to the same decision function. It cannot independently reconstruct the underlying registry match.
- Three USFS EDW Special Uses queries per site with parcel-union envelopes and backoff all timed out. The operator map search did not yield an authoritative georeferenced boundary. [Mountain maps](https://www.mtbachelor.com/the-mountain/trail-parks/mountain-maps) failed TLS, [regional operator](https://www.hoodoo.com) returned 403 on retry, the [community site](https://www.blackbutteranch.com) and [municipal recreation page](https://www.elkocity.com/departments/recreation/sno_bowl.php) returned 403. No operating distance is claimed. Obtain the permit polygons or an operator-confirmed map before applying the ≤5 m rule.

### County evidence

Repeated Deschutes zoning, destination overlay and subdivision envelope queries returned eight zone features, zero destination features and zero recorded subdivisions. [Elko master plan](https://www.elkocountynv.net/departments/planning_and_zoning/master_plan.php) and [recorder](https://www.elkocountynv.net/departments/recorder/index.php) returned 403. ArcGIS public search for Elko County zoning and subdivision plats produced no verified planning or plat index. [Parcel layer 1](https://www.arcgis.com/home/item.html?id=79c329dfa6d9440b923032cb2fb9d408) had no zoning, valuation or land-class fields. The Nevada state layer provided boundaries, insufficient for a class benchmark. Obtain the adopted plan, plat index and classified county roll. Elko dollars per hectare use projected parcel areas and 2026 net assessments. Missing medians leave high value unknown.

Deschutes Taxlots tables 3 and 7 supply class, acreage and roll values. Of 137 class 600 rows, 123 had a unique numeric lot join, positive acreage and nonnegative assessed total. Median AV_Total per hectare was $248.4091147130642. The 3× flag is separate from the two large-dollar review notes. For 1710000000101, the $1,260,988 assessment on 12,543.4 acres is 1.0000238513062747× median. The market split is $17,464,850 land and $0 improvements, with zero mapped footprint. The two assessments on 1610000001011 sum to the county total of $992,784. Neither site changes outcome on these flags.

[Microsoft Global ML Building Footprints](https://github.com/microsoft/GlobalMLBuildingFootprints) (ODbL, February 2026 extract) were clipped and unioned per parcel in the same UTM zones. Source links and hashes are in each site's follow-up record. Three map detections contradict the absence of assessed buildings. Inspect 7070007 (188.4976852104199 m²), 7080092 (199.2238082442933 m²) and 7080117 (35.658907587573864 m²) on current imagery or in the field. No footprint intersected 7080091 or the Oregon lots. Flags do not establish current occupancy.

### Replay

For a full rebuild, run the two original collection commands, then run `python scripts/snowrecon_us34_follow.py collect` before the original publish command. To update only the follow-up against existing cards, use the follow-up collect and publish commands. Use one fresh RULE10_WORK directory per run. Recheck the dated manual host findings before replacing the snapshot. Disk in KiB free at start, before extract removal and after tests was 7,997,532, 5,689,544 and 6,459,928. Meter recorded 383,094,337 bytes. A concurrent initial footprint transfer interrupted the counter, so allow an additional 128 MiB for the three footprint tiles, retry, catalog, discovery and other probes. Total remains below 2 GiB.

See the [static-source review](static.md) for the December 31 NAIP crops and contrasts, unavailable permit and zoning sources and [manual registry checks](lookup.md). Both comparisons remain unresolved.
