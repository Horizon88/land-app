# Utah · distinct return stops · 1 January 2027

[Phone cards](../../docs/snowrecon_us/ut110/index.html) · [Results](results.md) · [Summit pair](../../docs/snowrecon_us/report-ready/summit-cd728-729.md) · [Cache pair](../../docs/snowrecon_us/report-ready/cache-16-012-0001-16-012-0004.md)

**No new terrain clear.** The two existing pairs still require Rule 10, winter access, title, sale and avalanche review. Neither creates a claim or changes ranking, scoring or tiers. Keep and Pass are local review marks only. The inactive #411 comparison changes no status.

## Coverage

[Population](population.json) groups 1,358 unique Utah lot sets by county and sorted lot IDs. It retains saved measurements across the #571–687 ledgers, including the 1,197 revised-floor comparisons from #612, inputs from #584 and the M1 follow-ups, and the later boundary and road replays. Source labels are paths under data, with .json implied and .json.gz for ut85/compare. Repeated measurements do not count twice as sites. Original gap fields are footprint distances except where the source explicitly measured the endpoint. The [stop ledger](stops.json) uses endpoint distances throughout.

1,183 sets intersect a band. The inclusive bands are 120–150 m return, 130–170 m supported vertical or relief, or ≥150 m return and only a road miss through 2,500 m. The two priority pairs are additional.

|In band|Sets|Treatment|
|---|---:|---|
|Adjoining only|1,141|No common identity established by the historical layout|
|Identity unavailable|10|No assumed ownership|
|Multiple records|5|Separate holdings|
|Historical singles|3|No verified block in that source. Retained for review outside the 15-grid budget|
|CD-729 + CD-738 + CD-739|1|Prior road failure, 0 of 1,475 in reach|
|Eligible stop reviews|22|13 replays and 9 saved exhaustive Summit searches|
|Resort or club|1|Excluded. All eight known excluded layouts across the inventory sort last|

No five-station or sub-0.4 fit displaced an eligible replay. Retain the original station lists, adjoining-lot and boundary evidence in [Cache 16-021](../gate74d/reported.json), [Cache batch](../ut88/review.json), [Cache extensions](../ut92/review.json), [Cache pair](../ut94/review.json) and [Summit](../ut100/review.json). These are existing footprints. Fourteen native replays have zero recorded public intersection per source. For 16-021 the original PAD-US and state strips measure 2.490853888595047 and 1.7799550166756741 m wide respectively. Both stay intact under the #668 permitted_footprint predicate. No new clipping or connectivity inference. See the [width audit](../ut108/width.json).

## Method and checks

Fifteen native grids including both priority pairs. Reuse the 16-021 cache and require identical USGS windows, hashes and own floors elsewhere. On the same 3 m bilinear analysis grid use #689 highest-start propagation per distinct downhill stop with both cell slopes and arc grades 15–25°. No bottom-floor or coarse mask test. Count drops ≥150 m and mapped road gaps ≤1,000 m separately from supported starts. Preserve exact shortfalls including the 5.7373046875 m Cache miss. No road or capacity discretion. Cat and avalanche fields on cards describe the existing mapped traces. A straight connector is a distance diagnostic only.

After all eight Cache near-gate sets, the fresh Summit checks cover the three road-only misses, CD-730 and its combination with CD-725/726. For the remaining nine Summit layouts reuse [#659](../ut100/paths100.py), which maximizes start elevation at every stop using source-height ranks. The six overlapping Summit checks agree on endpoints, qualifying drops and in-range counts. Prior is the best recorded return, including longer routes outside reach. Saved searches report floor-supported stops. Newly measured rows also retain all in-range subthreshold maxima. No claim of identical paths under tied starts.

[MT96](mt.json) reproduced 23/1,137, best 157.9189453125 m at 784.0867941459047 m. [Sweet Grass](sg.json) reproduced 482.558837890625 m. [Calibration](calibration.json) checks all 70 lower-48 hashes and the Sweet Grass trio and Yellowstone Club exclusion in both modes. M1 on, M1b off. Shared code unchanged.

## Reproduction

Use the [v21.09 environment](../ut109/README.md) with data/ut110 on PYTHONPATH and existing shared caches. Run population110.py and publish110.py for offline tables. For live replay use a fresh .west/nv90 with marker ut110-scratch, retain the original stops.json elsewhere and start with no output stops file. Run data/s2p90/calibrate90.py (last JSON line), controls110.py, run110.py and publish110.py finish from the repository root. The [meter](disk.json) covers both controls and the Utah requests. Only marked scratch was removed. Run python -m pytest -q data/ut110 and node tests/ut110_browser.cjs for the scoped checks.
