# Lot 28 and Kenai control audit • 2027-01-02

No new lead or discretion. The existing #765 viewer cards remain floor-sensitive.
This is an evidence supplement to #772. No new report, registry or ranking.

## Montana

The current DNRC parcel-only export reproduces the positive shared edges in
[edges.json](edges.json). Lot 28 touches same-block lots 21, 29 and 33 along
808.616, 1,611.774 and 1,616.001 m respectively. The second ring reaches four
more lots. See [the earlier all-owner survey](../snowrecon_us_ak121/ring.json)
and the [source graph](../../docs/snowrecon_us/corners104/neighbours.json).
All eight pass the existing per-source width and depth check without trimming.
The 14 connected layouts include the single, three pairs and ten triples.
[Travel](travel.json) uses full-site centres and straight-line kilometres.
Resort and club affiliation and outstanding Rule 7 checks remain unresolved.

[Layouts](layouts.json) separates full-union sensitivity from the route-only
fit on 28 (five stations, sixth at 60.857027 km). For the reviewed triples
the intermediate fit removes lot 20 to show the original route pairs.

| Pair | Sixth station without 20, km | With 20, km | Diagnostic days without 20 |
|---|---:|---:|---:|
| 21 + 28 | 60.412495 | 59.727358 | 3.417159 |
| 28 + 29 | 60.397561 | 59.748960 | 3.143309 |

Lot 20 is `centroid_only`. Neither pair has a snow floor. No addition supplies
a demonstrated track, missing road reach or capacity needed to cross three days.
The six [native replays](native.json) hold the previous 2,195.799866 m sensitivity
level fixed solely for comparison. The 970.288 m cat route and 423.443 m return
line stay on 28 with 150.232666 m return drop and an 814.057445 m stop-to-road
distance. Each retains 10,694 m² overhead exposure, up to 39.942333°.
The file includes steep share and sustained run length. These are diagnostics.

The six slots cover the anchor, new pair, an example for each remaining outside
lot and the highest remaining coarse span. Four earlier diagnostics come from
[#765](../snowrecon_us_pilot120/roles.json). The other four have only 10 m
estimates with exact figures and reasons. Their role checks concern the known
route only. Alternate tracks there remain unmeasured.

[Sweet Grass](benchmark.json) still surfaces first + north + west. Capacity
alone (4.742420 to 7.797399 days) cannot justify west. The primary track misses
it, but the archived base-west alternate cat route uses 827.099 m of west
and shares the trio return base. Steep review and unresolved affiliation remain.

## Kenai

One paced retry of 002603 returned HTTP 200. Ground class 2 supported 3 of
14 centres and 2,450 of 6,174 samples. Previously 002614 supported 5 of 14
and 2,835 of 6,174. [Control inventory](controls.json) found zero NGS marks
or TNM 1 m products in the combined bounds. None of 15 Alaska DGGS DTM
extents intersected. No independent pair for #463, no solver or LAZ-derived
terrain verdict. Only these two windows are `closed_by_data: no independent controls`
for this round.

## Verification

Run `python -m pytest -q tests/test_route122.py tests/test_ak121.py tests/test_pilot120.py`
and `node tests/pilot120_browser.cjs` from the repository root. The latter follows
the existing map link at 390 and 1280 px. The unrelated historical dossier-suite
stop at docs/snowrecon_b71_r16.html is outside this lane.

The collection functions in scripts/snowrecon_route122.py use the pilot120
meter and marked scratch. Order under run() was survey, native, routes,
exposure, ledger, MT complete cleanup, inventory, retry, checks, finalize_controls,
finish. Do not repeat the single retry. [Disk log](disk.jsonl) records
43,294,693 downloaded bytes. The Phase 4 tile ranges fed the identity check
and six replays before MT cleanup. Kenai's single LAZ fed only the support
test before final cleanup. Shared caches were retained.
