# Search areas and whole lots in Plot Swipe

## Which geometry is being scored?

The December 31 audit covered 3,850 option appearances in 78 lists. The historical survey inputs remain available for reproducing previous screens. The live map and score use the geometry in `snowrecon_search_areas.json` for North44. The ID, saved decision, note, pin and link still belong to the original option. A shared municipality, district and parcel number joins N44-03 and N44-12 on 歌登大曲 1541-1. The first option also includes 4991.

| List | Search footprints | Converted to whole lots | Still unranked |
| --- | ---: | ---: | ---: |
| North44 | 15 | 12 | 3 |
| Honshu | 32 | 0 | 32 |
| Resort belt | 1 | 0 | 1 |
| Other Japan and all US | 0 | 0 | 0 |
| Total | 48 | 12 | 36 |

The audit compared polygon parts and rings, strip patterns, bounds, parcel keys, source labels and construction methods. Rectangularity alone cannot establish provenance.

* North44's scan in `snowrecon_polygons.py` copies a terrain mask. Only the scan strips get a closing operation (0.000004° outward and inward, under a metre across a seam). The resulting dashed area retains disconnected regions. Whole cadastral polygons are unioned without closing. Their holes, disconnected components and individual lot references survive. N44-02, 04 and 07 have no assigned main lot. A corner contact cannot identify a purchase.
* Honshu's `outline` fallback in `snowrecon_honshu.py` uses a mapped ski footprint or buffered lifts. The source marks 32 as OSM rather than parcels. Four other legacy sites and HON-EDGE use parcel geometry. RB-001 is an unresolved terrain corridor. RB-002 has parcel resolution.
* US parcel assemblies include genuine rectangular surveys. Western source polygons and Montana parcel lookups supply boundaries. The owner-windows search selects parcels within a window and publishes their geometry. The window itself is not the card.
* Against the 2026 MOJ archives, intersection over union of the published outline with the dominant matching cadastral polygons was 99.62% for SR-OSA-B01 (three dominant lots, exact full membership unverified), 99.99% for MP-01 (two), 99.84% for B3-01 and 99.88% for B3-06 (one each). These are the two B3 entries. Akaigawa R93-1a6410910877 has two mapped parcels. No sampling square was substituted for any of these.
* Rechecking the SR-OSA-B01 outline against unsimplified A13 found 0.143503% protection forest beyond the 5 m boundary exception. The dominant parcels also intersect it. The former ski area is still treated as abandoned. MP-01 has 0.00001% national forest wholly within the exception, flagged for review. These checks use the live outline, independent of any return study.

## Reproduction and limits

Run `python scripts/snowrecon_search_areas.py /path/to/hokkaido.osm.pbf` with the project's geospatial dependencies and the Hokkaido extract matching the score-road manifest. By default the reviewed lot polygons are pinned in the output. Append `--refresh-lots` to reacquire them. Five options match hash-checked MOJ 2026 archives for 01514 and 01512. Seven use the AMX 2024 public tiles, following matching district and lot numbers across tile boundaries. Check the exact label and spatial intersection for every match. These are mapped outlines, with no claim about title, availability or legal access.

Recompute area in local projected metres. Intersect the full union with unsimplified A13 national and protection polygons. Prefectural absence relies on municipality coverage. N44-06, 09, 14 and 24 remain unknown for prefectural forest. A confirmed clear result requires all three zeros. Existing boundary and natural ski-through exceptions still apply.

Use the nearest eligible mapped road line to the polygon area, then model travel from that road point. Modelled approaches can leave the property. Snow depth uses G02-12 at the new low point. Vertical receives credit only where the snow floor passes. Continuous return uses the existing 30 m steepest-descent chords, constrained to the polygon including holes. This differs from a connected elevation span or a profile along a particular 10 m route. Run 135 measured the historical masks, so those returns cannot establish whole-lot performance. N44-10 uses DEM1A on a 5 m grid with DEM10B void fill. Other options use DEM5A where available and DEM10B elsewhere.

Use `node scripts/research_inventory.cjs --score-snapshot` for option checks and `--lands --tabs` for the cross-list leaders and tab counts. Search-only entries have no score in the snapshot, cannot absorb other options and sort after measured lots. Confirmed operating resort or club land stays last. Browser tests cover both basemaps, the unresolved area and both links to the shared lot.

## North44 inclusion rule

The historical scan's `metrics.chiban_main` in `data/snowrecon_decks.json` is the inclusion list. Each label must resolve to exactly one matching cadastral record intersecting the mask. Use the complete polygon of every such record, even when it contributes only a small fraction of the mask. Do not add incidental neighbours or infer parcels from proximity. For example, N44-06 includes 6519-1 and 6520 alongside 6634-1 because all three were named.

Percentages below are shares of the dissolved search area covered by each included lot, computed in local projected metres. Residual area is not assigned. The score and permit calculations use the entire union of the named lots.

| Window | Included district and lot numbers with share of window |
| --- | --- |
| N44-02 | No assigned lot |
| N44-03 | 歌登大曲 1541-1 (90.52%), 歌登大曲 4991 (5.49%) |
| N44-04 | No assigned lot |
| N44-06 | 上士別町 6634-1 (90.34%), 上士別町 6519-1 (2.81%), 上士別町 6520 (2.24%) |
| N44-07 | No assigned lot |
| N44-08 | 珊瑠 1533-1 (57.85%), 珊瑠 1534-1 (17.45%), 一の橋 1335 (8.83%), 一の橋 1333 (8.48%), 一の橋 1334 (7.38%) |
| N44-09 | 字日進 726 (99.05%) |
| N44-10 | 歌登毛登別 1548-1 (97.40%) |
| N44-11 | 風烈布 495-1 (79.21%), 風烈布 496-1 (9.92%), 風烈布 水-21 (3.92%), 風烈布 495-3 (2.87%), 風烈布 496-3 (2.00%) |
| N44-12 | 歌登大曲 1541-1 (90.08%) |
| N44-14 | 多寄町 2222 (73.44%), 多寄町 2216 (8.36%), 多寄町 2381-4 (2.59%) |
| N44-18 | 982-17 (32.15%), 982-21 (29.02%), 982-18 (23.03%), 982-20 (9.66%), 982-1 (5.18%) |
| N44-19 | 字オシラネップ原野 1139 (30.33%), 字シラトリマップ 925-8 (9.89%), 字オシラネップ原野 1018 (9.64%), 字オシラネップ原野 1138 (8.81%), 字オシラネップ原野 1007 (7.93%), 字オシラネップ原野 1014 (6.16%), 字オシラネップ原野 1021 (5.97%), 字オシラネップ原野 1012 (5.30%) |
| N44-24 | 上渚滑町中立牛 764-1 (35.51%), 上渚滑町中立牛 765 (26.93%), 上渚滑町中立牛 766 (22.87%), 字オシラネップ原野 997-7 (4.14%), 字オシラネップ原野 937-1 (3.55%), 上渚滑町中立牛 767-1 (3.01%) |
| N44-28 | 字オシラネップ原野 1370-1 (80.05%), 字オシラネップ原野 612-1 (4.45%), 字オシラネップ原野 737 (3.79%), 字オシラネップ原野 738-1 (3.64%), 字オシラネップ原野 739-1 (2.46%) |

## Whole-lot land use and permits

Use the pinned A12 and A13 archives and N03-20260101_01_GML.zip under `A13_DIR`. Under `SNOWRECON_LANDUSE_CACHE`, provide A09-18_01_GML.zip, A29-19_01_GML.zip, A10-15_01.zip, A11-15_01.zip, A15-15_01.zip, W01-14.zip and W09-05.zip. The Hokkaido PBF supplies OSM water. File hashes must match the existing permits and land-use manifests. The MAFF 2026 geometry-only queries use the standard permit cache. The output records the combined response digest. Only the source geometry is used for calculations.

The existing permit profile measures agricultural zoning separately from actual mapped MAFF fields. Agricultural zoning over 0.05% triggers 農振除外 + 転用 review and fails the no-farmland filter. The heavy threshold is over 5%. More than 1 ha of private forest-plan overlap prompts 林地開発許可 review. A permit warning alone has no scoring or blocking effect.

The existing land-use rule assesses park and reserve zone severity, W01 dam points and the union of W09 and OSM water. Water above 500 m² or 0.1% blocks a plot. A dam point alone is recorded for review. A land-use block remains independent of the score. The three unresolved masks have unknown whole-lot checks.

The Hokkaido return warning uses the 10 m shortfall band from the Yubari and Furano screens. The reviewed Esashi measurement of 138.43 m is also flagged by request. Near miss describes the return only and never waives a failure.
