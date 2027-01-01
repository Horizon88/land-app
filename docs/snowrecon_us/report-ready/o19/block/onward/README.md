# MT-O19 approach and native continuation

[Phone report](../../../mt-o19-native.html) · [Road evidence](segments.json) · [Native comparisons](measured.json) · [Remaining estimates](queue.json)

## Access

The connector and seven TIGER segments use the earlier actual endpoint. Segment numbers match the [crossing ledger](../walk.json). Cadastral metres come from the split line. TIGER lengths are retained separately at original precision. The Montana public-land polygon and DNRC boundary differ slightly on the connector. Neither grants passage.

County inventory and public maintenance use a 15 m buffer per class. Those intersections can overlap. The separate MDT on-system and off-system road log is an end-of-2020 snapshot according to layer metadata. Each record gives exact overlap, proximity and the largest offset among 21 equally spaced samples. No legal road status follows from proximity, a public manager, or winter service. No route-specific snowcat authorization was found. The county system map pages did not yield usable PDFs. HTTP success alone can mean a placeholder. The two earlier denied Forest Service indexes were excluded.

## Native comparison

The 12 replays follow the original 12 and exclude all earlier native layouts. The 46 remaining estimates include ties. IDs 13–24 identify measurements, not parcels. Each connected footprint uses retained polygons, its own qualified station fit, the standard 3 m analysis grid from verified 1 m samples, route checks and native D8. Capacity uses reachable terrain. Matching estimates and measurements were calculated separately. The choice compares steep percentage and sustained length across footprints. Absolute steep areas count 9 m² per steep analysis cell. A smaller footprint can contain fewer such cells while having a larger steep share.

## Offline rebuild

    .venv/bin/python scripts/snowrecon_publish_o19_114.py build
    .venv/bin/python -m pytest -q tests/test_o19_114.py tests/test_o19_115.py tests/test_onward116.py
    NODE_PATH=.west/node_modules node tests/o19_114_browser.cjs

Collection stages are separate from publication. The onward, records, rules and MDT scripts query public sources. Replay stages prepare, acquire, replay and steep use lane-specific scratch. The close function consolidates stage logs and removes only that scratch. The cumulative 536870912-byte cap in disk.json overrides inherited stage defaults. Shared tiles remain in place.
