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
