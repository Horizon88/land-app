# Montana ranks 121–165 and Oregon retries 11–22

[Phone cards](../../docs/snowrecon_us/mtfinish/index.html) · [Exact tables](../../docs/snowrecon_us/mtfinish/summary.json) · [Parcel evidence](parcels.json) · [Controls and transfer](run.json)

## One Montana site accounts for seven route comparisons

The last 45 layouts from [the pinned split](../snowrecon_us_queue111a/README.md) contain 10,187,938 stops counted per layout. Of 11,540 drops ≥150 m, 2,105 end within 1,000 m of a TIGER road. Of those, 1,531 start at or above the retained footprint's own R0 floor. The return may end below the floor. No scores, access rights, discretion outcomes or classifications changed.

- **122, 124, 126–130** retain the same 162.933349609375 m route ending 298.75053301348777 m from a mapped road. Rank 122 alone (43159405101010000) has 151.36401392177277 m above 2112.3603513126022 m, eight stations, r² 0.796702856565152 and 508.84765625 m relief. Its seven neighbours include four matching edge contacts. The one-lot option preserves 4.081928655629677 historical days. Rank 124's three lots give 6.221049954703143 days. Both historical routes cleared sustained steep cells. Rank 122 has 1.239482020010326% above 35°, a longest steep run of 42.426406871192846 m and 86 m² of exposure above the return. Avalanche review remains open.
- On 129, the unrestricted 180.778564453125 m line starts at 1922.4854736328125 m, below the floor. The parent route starts at 2212.20654296875 m and ends at 2049.273193359375 m. The ledger preserves both and checks the parent's endpoint elevations on the larger grid.
- **123, 125, 131** have 138.06644071161963 m of vertical. **132** has 2.7273910431156634 prior days. The other 34 layouts have no stop satisfying both thresholds. Ranks 135 and 136 miss return by 0.25830078125 m. Their own floor of 2115.5574152256295 m leaves 117.54829766499552 and 76.63789727437052 m vertical respectively, so neither is a single miss.
- The seven retained comparisons share an inferred ranch entity. No direct resort, building, high-value, subdivision, mapped easement or exchange flag was found there. The nearest operating feature to 122 is 57427.05328114654 m away. Private passage, winter service, deed terms, indirect resort or club ties, title and sale status remain unresolved. Straight-line distances in km for 122 are 12.4 to an airstrip, 20.5 to a public airport, 68.5 to airline service, 510.2 to a major airport, 24 to a town, 79.3 to a city of 50k and 210.3 to a city of 100k.

Every row retains previous measurements, current R0, stops, trip distances and parcel references. The 1 m inputs feed a 3 m routing grid, using the #693 stop method. Five native grid hashes cover 38 layouts. Seven legacy layouts use the recorded 1 m source windows with 3 m bilinear analysis and a fresh digest. Ranks 133–136 preserve the original comparison window when extending east. Capacity, route clearance and exposure refer to earlier routes only. Mapped distance establishes no right of entry. The built flag on 47169809101010000 remains visible. Map intersections on other sites are recorded lot by lot, including the conservation layers at 138.

## MT-O19 survey

[Historical terrain and approach](../../docs/snowrecon_us/report-ready/mt-o19-survey.md) · [Earlier resort checks](../snowrecon_us_mt_o19_alt/rule10.json)

1. The six parcels have 43 directed cadastral contacts including corners, with 14 distinct external neighbours. We verified the shapes in a common export. Each layout lists all outside neighbours and the subset with positive shared length and matching complete identity. Opaque IDs are local to a query area. Point contact alone grants no connection. The six layouts retained shared edges after #668 trimming. Up to 5 m in both width and depth stays intact. Each return still fits. A boundary survey remains necessary.
2. The complete tuples matched in memory. A name-based classification suggests a timber or resource company, with precise legal form unknown. No NCED, state conservation, PAD-US easement, BLM acquisition or historical sale, or forest exchange feature intersected any of the six parcels. Recorded terms, deed limits, title and current sale status are unknown. The earlier approach has 16,241.50146694703 m without verified winter service. No private route was inferred.
3. The pinned operating polygons, exact resort comparison, club-code comparison, Yellowstone Club name or address controls and subdivision checks returned no direct flag. All six lack a mapped building or high-value flag. Ultimate ownership and private club coverage remain unresolved. The six comparisons share one 172.4990234375 m return, 179.29998685665922 m from a road. Five have historical evidence for both routes. The 11 + 14 + 15 layout retains its cat-route failure.

## Seven composite discrepancies resolved

All seven used one historical grid. We matched all three component digests independently. In a diagnostic array, zeroing the exterior of the survey and reference windows reproduces both the historical SHA-256 and 327,505 changed cells. The 8,339,382 exterior zeros are absent from the native terrain. Only ranks 91–93 touch them, with 1,088,217 affected 1 m cells each. Their relief falls from 1990.5472412109375 to 658.490966796875 m. Ranks 94–97 are unchanged. The full native reconstruction matches #702 and retains 145.2567138671875 m return and 83.15930555277373 m vertical. The zero-filled reconstruction is diagnostic only. Historical capacity on affected land requires independent verification.

## Oregon

All twelve remain pending lidar. No new DOGAMI project appeared and none has two valid controls. TNM returned the known tile for 12 and 21. The other ten queries returned HTTP 504 twice, leaving new-product availability unresolved. The shared native tile's full pixel hash, shape, dtype, nodata, CRS and transform match the original. The table retains the earlier missing and required cell counts for that identical tile.

## Reproduction

Use a fresh /tmp/sra112 directory with the repository GIS environment and shared caches. Run three Montana replay batches (121–137, 138–152 and 153–165) and retry transient Oregon failures once. Public endpoints can change. No registry lookup is needed.

```sh
export PYTHONPATH=scripts:data/gate76d
python scripts/snowrecon_mtfinish.py prepare land oregon acquire diagnose controls
python scripts/snowrecon_mtfinish.py oregon hood replay compare travel publish
python data/s2p90/calibrate90.py
python -m pytest -q tests/test_mtfinish.py
node tests/mtfinish_browser.cjs
```
