# Utah forest corners · La Sal and Abajo

**Closed by station data for the sampled edge groups.** No qualifying fit, no native shortlist and no new verified lead. The bounded corner screen has now run across all Utah audit regions. This measures survey coverage only. Unsampled land and cross-county extensions remain outside this conclusion.

## Earlier sites first

[Part 0](prior.json) carries forward #782. Neither B04 nor B05 has an untried verified shared edge. U10-1 still lacks 781,064 native cells. No new data changed those results.

[Iron](iron.json) recovers the missing start for D-0316-0319-0000 with each D-1143 lot. The two pairs and their two D-0342 extensions share one archived return trace. On the original aligned 3 m analysis grid from native USGS 1 m data, start 2972.221435546875 m minus end 2823.0400390625 m reproduces 149.181396484375 m exactly. The start is **57.71627731602075 m above** the archived 2914.5051582308542 m floor. The return is **0.818603515625 m short**. Discretion with steep review only. This comparison uses the archive floor without granting any new extension credit. Identity and Brian Head control remain unresolved. The anchor has a high-value flag. Missing records stay unknown.

The [meter](disk.json) includes two serial reads of the same product, each 131,072 + 1,021,032 bytes. The first cropped reprojection gave 149.173095703125 m and was discarded. Both temporary copies were removed after use. The accepted replay records use and deletion times. Shared caches were kept.

## Forest survey

Neither county had cached SGID polygons. The [inventory](inventory.json) retains 142 Grand and 296 San Juan records from bounded SGID queries along PAD-US Forest Service lines. Of 438 records, 27 exceeded the exact 5 m discovery gap and six were prior or excluded. The 405 discovery fits include prior 27S25E055400. Station counts were 352 with two, 47 with three and six with four. “Missing coverage” describes the local 10 m grid. It does not exclude a site.

The [466 cached windows](windows.json) include 228 screened and 238 empty inputs. Of those empty inputs, 215 lacked mapped private area, 17 had no parcel hit and six retained zero intersection. The [proxy ranking](proxies.json) keeps 1,263 S2 and 17 S2-P paths whole. A crossing indicates where to look, never how much return a parcel provides. No mask or bottom-floor cutoff was applied.

[Ring and fit table](groups.json) includes the eight fresh path hits and four additional anchors per county ordered by station count then area. L16 needed a wider query for another parcel part. Its [first attempt](expanded.json) is superseded. The 46 contacts come from the same exports as the anchors. Two comparison services required authentication (499). The public San Juan GP schema lacked complete comparison fields. Neither county yielded verified entity and mailing matches. No adjacent lot received floor credit. Public overlaps use per-source permitted_footprint width and depth. The retained geometries use EPSG:32612.

[Station bounds](station-bounds.json) cover all 411 edge records in 76 county-local intersecting components, including point contacts. Every retained subset centroid stays within its component envelope. Expanding the 60 km station search at the envelope midpoint by 112 km per degree of half the summed spans bounds possible station counts from above. Even allowing every connection, 66 groups have at most two stations, five at most three and five at most four. This bound applies to sampled geometries only.

| Retained layouts | Two stations | Four stations | Five stations | Native shortlist | Measured |
|---|---:|---:|---:|---:|---:|
| Grand | 4 | 0 | 0 | 0 | 0 |
| San Juan | 8 | 4 | 0 | 0 | 0 |

The [measurement table](measurements.json) is empty. Six stations are required. No slope, route or lidar verdict follows from missing fits. Resort geometry showed no overlap on these 16 anchors. Control, subdivision clearance, title, easements, owner type, winter access and sale remain unresolved. Cards show available building and value flags and seven travel distances in km. No new plot was picked or reported for peak photography.

## Coverage across Utah audit regions

| Survey | Discovery records | Rings | Contacts | Layouts | Native checks selected |
|---|---:|---:|---:|---:|---:|
| Wasatch and Bear River · #740, #745, #768 | 3,183 | 10 | 72 | 8 | 8 |
| Uintas · #768, #782 | 677 | 13 | 76 | 20 | 15 |
| Wasatch Plateau, Tushars and Markagunt–Aquarius · #780 | 2,867 | 30 | 297 | 58 | 15 |
| La Sal and Abajo | 438 | 16 | 46 | 16 | 0 |

The dedicated Uintas survey replaces the 922 pilot records and three pilot rings. Eight of its 15 selections were measured, six lacked a product and one remained partial. Selection does not imply a measurement.

## Verification

Run the numbered scripts with the prior Utah lane dependencies on PYTHONPATH. Acquisition order in a fresh workspace is lane, Iron, collection, ranking, source probes, bounds, blocks and flags. Run report123.py for this report alone, then node scripts/dossier_targets.mjs. Test with pytest data/ut123 and node tests/ut123_browser.cjs.

The [calibration](calibration.json) and [extension controls](controls.json) match #782 byte for byte. M1 remains on, M1b and #411 off. Sweet Grass and Adams remain unresolved. The existing Japan docs/snowrecon_b71_r16.html stop and Weber 117 test_origins_and_registry alias issue remain outside this lane.
