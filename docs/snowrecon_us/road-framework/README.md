# Approach road inventory · 30 December 2026

The 106 approaches from [the county review](../county-roads/sources.json) include 878 segments. Of the 785 with unknown winter service, 83 match a road class across 13 layouts. These include repeated approaches. Of those matches, 55 fill a previously unknown class and 28 supplement an existing inventory label. No new source establishes plowing over a complete additional segment. **785 remain unknown**, 92 have plow evidence and one has a seasonal closure. The weakest segment leaves 105 approaches unknown and one seasonally closed. Legal access still needs grant terms on 62 approaches and lacks verified continuous public access on the other 44. Sweet Grass is outside this inventory.

| State | Winter unknown before → after | Class matches | Public layers and fields |
|---|---:|---:|---|
| MT | 560 → 560 | 57 | [MSDI](https://services.arcgis.com/qnjIrwR8z5Izc0ij/arcgis/rest/services/Montana_Transportation_Framework/FeatureServer/0) coded Ownership, [Gallatin](https://services3.arcgis.com/JuknJLoAEm9DTWXh/arcgis/rest/services/Gallatin_County_Roads/FeatureServer/2) MAINTENANCE and [MDT](https://services1.arcgis.com/dKlvxNSUvl36IGMp/arcgis/rest/services/Winter_LOS2020/FeatureServer/0) ROUTE_ID and CC_LOS_ID on active state-maintained routes. No additional MDT match. |
| ID | 142 → 142 | 23 | [ITD local inventory](https://gisp.itd.idaho.gov/server/rest/services/GDWarehouse/LocalRoadInventory/MapServer/1) LRI_Jurisdiction_Primary. Benewah 50, Bonner 90, Boundary 110, Shoshone 400. |
| UT | 72 → 72 | 1 | [UGRC](https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/UtahRoads/FeatureServer/0) STATUS, CARTOCODE and ACCESSCODE give no jurisdiction. [UDOT](https://services.arcgis.com/pA2nEVnB6tquxgOW/arcgis/rest/services/sn_gdb/FeatureServer/0) roadname, routepriority and servicestatus identify SR-39. Check seasonal gates before relying on priority 3. |
| NV | 11 → 11 | 2 | [State routes](https://gis.dot.nv.gov/arcgis/rest/services/Roads_StateMaintained/MapServer/0) returned RouteID but null JurisdictionCode and geometry in both queries. [NDOT crew lines](https://gis.dot.nv.gov/arcgis/rest/services/Authoritative/Maintenance_Crew_Linear/MapServer/0) DOT_DIST and ROAD_NUMBER establish maintenance class only. No winter assignment layer found in the [maintenance map](https://gis.dot.nv.gov/arcgis/rest/services/ArcGISOnline/MaintenanceMap/MapServer). |
| WY | 0 → 0 | 0 | [WYDOT snow routes](https://services1.arcgis.com/e5t4ywWgRBNUuDeU/arcgis/rest/services/WYDOT_Snow_Plow_Routes/FeatureServer/0) has MAINTAIN. [Highways](https://services3.arcgis.com/HVjI8GKrRtjcQ4Ry/arcgis/rest/services/WyDOT_Highways_OpenData/FeatureServer/0) has route identifiers only. No Wyoming approach in scope. |

County matches still need an alignment-specific plow assignment. Boundary's existing plow evidence remains in place. Shoshone's service trigger does not identify individual plowed roads. See the county review for sources and unsent drafts. Federal classifications do not establish Forest Service control. The [MVUM](https://apps.fs.usda.gov/arcx/rest/services/EDW/EDW_MVUM_01/MapServer/1) endpoint timed out again. Obtain current district motor-use dates, closure orders and maintenance limits. A road class alone establishes neither a right of passage nor winter service.

## Reproduction

From a checkout with the #403 commit 826d6ca0 available, run these commands with an empty scratch directory outside the checkout.

```
python scripts/snowrecon_road_framework.py fetch "$work"
python scripts/snowrecon_road_framework.py publish "$work"
python -m pytest tests/test_road_framework.py tests/test_county_roads.py
```

Each winter record links to [query receipts](queries.json) through framework_queries. The framework entry measures the original path fraction in local UTM against the union of 12 m buffers per layer and class. A high-confidence spatial match requires at least 60 m and 85% coverage. A competing class covering at least 60 m and 20% blocks assignment. Confidence describes the geometry only. The selected match is the longest qualifying class, otherwise the longest geometric overlap for diagnosis. Of 702 unresolved classes, 460 had overlap without a usable class, 219 had no qualifying overlap and 23 lacked an alignment. The original inventory labels and grant evidence remain available. Only blank jurisdiction classifications are filled.
