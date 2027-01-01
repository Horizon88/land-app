# MT-O19 native comparison

The [phone card](../mt-o19-native.html) uses the six O19-A rows in [the endpoint ledger](../../../../data/snowrecon_us_queue111a/endpoints.json). The order is ascending lot count, then cadastral key. Labels 03a and 03b distinguish the two lots in section 03. The route detail and elevation screen use UTM 12N. Retained boundary geometries use EPSG:5070.

## Offline checks

Run from the repository root with the existing SnowRecon Python environment. The audit uses the pinned snowline cache. No station downloads are made.

```sh
python scripts/snowrecon_audit114.py
python scripts/snowrecon_publish_o19_114.py compare build
python -m pytest -q tests/test_o19_114.py tests/test_ravalli113.py
NODE_PATH=.west/node_modules node tests/o19_114_browser.cjs
```

## Evidence collection order

The original run used the following stages. Rebuilding the public evidence requires the local shared caches and metered public services. Preserve the frozen comparison and request log when running a new survey. Leave denied sources alone.

1. Run the control, parcels, fits, acquire and replay stages of `snowrecon_o19_114.py`. Native samples come from the two overlapping USGS windows in [the identity record](basin/native.json). Each destination centre is transformed to the source pixel before sampling. Every lot is retained after per-source trimming.
2. Run `snowrecon_o19_summit114.py` while the grid is present. This checks the longer ascent to the summit separately from the head of the return. Both routes exclude sustained steep cells.
3. Run the entity, land, permits, original, road, rights, maps, crossings and operating stages of `snowrecon_o19_public114.py`. The original road reconstruction uses the historical triple. The alternative starts from the actual return endpoint. Inventory proximity and plow coverage carry no inference of legal passage.
4. Run the floor audit and the comparison. The close stage consolidates the meter and deletes only the lane scratch directory. Build the card from frozen evidence.

Historical fields are comparison inputs only. The current status requires native identity, the start above its own governing floor, clear tracks, and the common terrain gates. Rule 7 and indirect control remain open. No changes to the shared evaluator.
