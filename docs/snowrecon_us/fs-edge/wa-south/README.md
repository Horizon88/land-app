# Southern Washington forest edges

**Zero new sites.** All eight distinct high corners already appear in earlier reports. The four connected blocks in Cowlitz and Lewis counties yielded 143 layouts. Each contains a previously reported lot, including every layout that clears the coarse terrain screen.

| 10 m R0 screening result | Layouts |
| --- | ---: |
| Pass before deduplication and lidar | 22 |
| Steep terrain review | 23 |
| Near | 2 |
| Fail | 96 |

All 143 final outcomes are `known_site_variant`. Each ledger row points to its prior sources. No new lidar claim, pass, discretion decision, travel estimate or due-diligence lead was issued. No lidar bytes were requested. The empty shard adds no cards to Plot Swipe.

## Search and limits

- The search follows 1,225.34 km of PAD-US 4 USFS fee boundaries in 13 R0 cells intersecting Washington south of 47° by centroid latitude. Three border cells have centroids outside Washington. Only Washington parcels were queried. Parcel counts match object IDs in all batches. The 4,438 records count appearances by cell. Two high corners appear in both cells 250 and 269.
- Washington Current Parcels provides no owner field for this analysis. Blocks use **contiguity (no owner field)**. Common ownership and private title remain unknown. TIGER AIANNH excludes reservation intersections. No public overlap was accepted without source confirmation of private class. The ledger distinguishes erosion diameter from boundary penetration depth and records 531 overlaps at most 5 m wide.
- A high corner requires positive forest contact within the shared 10 m tolerance and a DEM maximum at least 150 m above the cell floor. Thirteen small footprints had no DEM pixel centre and 24 records lacked usable identifiers. Both outcomes remain explicit.
- Four rounds of adjoining parcels cover all connected extensions up to five lots. Full lots extend beyond cell edges without an acreage cap. The shared builder routed all 10 singles, 30 pairs and 103 triples as unions. Each block had a short layout clearing the coarse screen or qualifying for steep review. Every four- or five-lot extension would still include a known high corner.
- The shared steep warning requires a mapped cat route and descent avoiding sustained steep cells. The 5 m discretion limit uses unrounded values. Coarse results confer no new lidar verdict.

## Evidence

[Report by cell](report.json) · [Coverage and retries](plan.json) · [Compressed ledger](../wa-south.ledger.json.gz) · [Empty shard](../wa-south.json) · [Due diligence](handoff_dd.json)

Run `python scripts/snowrecon_fs_edge_wa_south.py` with the existing Washington PAD-US archive in the PNW cache and network access for public inputs. The adapter imports the shared forest-edge builder. It stops before publishing if any new high corner requires lidar. Run `python -m pytest tests/test_fs_edge_wa_south.py` offline to verify the published evidence.
