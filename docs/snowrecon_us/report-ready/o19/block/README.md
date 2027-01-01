# O19-A · 1 January 2027

[Site and crossing tables](../../mt-o19-native.html) · [Native results](results.json) · [Individual footprint fits](candidates.json)

The search holds the short loop on 15 fixed. Six recorded parcels plus four matching neighbours with shared edges give 75 connected layouts of up to five parcels containing 15. Adjacency uses retained geometry after source-by-source public trims. The station fit uses each union. The capacity screen counts eligible 3 m analysis cells above that floor and uses available vertical before testing route connectivity. Its estimates are for ordering only.

Replay 1 reproduces the original pair. Five more earlier measurements are in [the comparison](../comparison.json). Replays 2–12 test the highest remaining estimates. Selection compares verified route capacity. The other 58 layouts stay unconfirmed. The table uses supported vertical separately from full relief. All twelve replays derive from 1 m USGS data with four centre checks. The [D8 screen](hazard.json) measures positive drops from contributing cells to the descent at their drainage entry, with nearest-neighbour canopy sampling. Avalanche exposure remains unresolved.

## Evidence sequence

The collection scripts use scoped public queries and a private scratch directory. Do not rerun on the published package. The access walk intersects the actual connector and TIGER segments with Montana DNRC parcels, splits at every boundary and checks each opaque parcel label at the midpoint of its longest interval. Entity and mailing comparisons occur in memory. X labels are local to this walk. Disagreements with the state public map stay unknown. No mapped ownership class establishes public passage.

1. The o19_115 access and ring stages establish the recorded block. The access115 check and pages stages record public coverage and static sources. The witness115 check and resolve stages reconcile the final classes.
2. The block115 prepare, acquire, scan and replay stages use the earlier retained six, the new ring trims and the shared stop method. The hazard115 stage uses the same native window.
3. The public115 stages cover control, maps, land, overlay, search, supplemental checks, permit coverage and patents. Failed sources remain in the request log. The archived GLO comparison cannot establish a conveyance. Keep denied endpoints closed.
4. The publish_block115 close stage consolidates requests and removes only this run’s scratch. The cumulative budget in disk.json governs over inherited per-stage defaults. Retain shared tiles.

## Offline verification

From the repository root run these commands with the project dependencies installed.

    python scripts/snowrecon_publish_o19_114.py build
    python -m pytest -q tests/test_o19_114.py tests/test_o19_115.py
    NODE_PATH=.west/node_modules node tests/o19_114_browser.cjs

These commands use saved evidence. They require no terrain downloads or cadastral requests.
