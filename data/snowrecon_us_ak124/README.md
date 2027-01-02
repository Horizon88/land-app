# Anchorage and Mat-Su • 2 January 2027

**Alaska remains pending (throttled / unverified).** All three archived windows
failed #463. No LAZ surface entered terrain evaluation. No lead, new layout,
discretion or regional exclusion. The [#789 priority and block evidence](../snowrecon_us_ak123/README.md)
and [archived neighbour review](../snowrecon_us_ak64/README.md) remain in force.

| Window | Source | Class 2 points | Centres supported | Grid errors >0.5 m / pairs | Max m | Native-centre errors >0.5 m / pairs | Max m |
|---|---|---:|---:|---:|---:|---:|---:|
| Anchorage 63526771 | 2015 LPC | 2,840 | 14/14 | 20 / 6,152 | 0.537841 | 20 / 6,152 | 0.537841 |
| Anchorage 63536773 | 2015 LPC | 1,008 | 9/14 | 60 / 4,196 | 0.853181 | 60 / 4,196 | 0.853181 |
| Mat-Su 6VVP00456 | 2019 B1 EPT | 2,614 | 14/14 | 196 / 6,119 | 0.979615 | 15 / 5,559 | 0.693989 |

[Exact results](tiles.json) include every centre, fit, source and control.
Counts include repeated sample locations across overlapping windows. The
#463 implementation requires class 2 within 1 m of all 14 centres and no
error above 0.5 m on either comparison. The Anchorage 1 m grid and pixel
centres coincide. Mat-Su uses a 3 US survey foot raster, converted to metres.
These are two checks against each matching OPR, not independent surveys.

## Acquisition

The [serial log](disk.jsonl) starts at 08:00 UTC after #789's 07:00:04
throttle. The two Anchorage transfers matched catalogue sizes. Mat-Su
returned 429 at 08:19:24 and 08:21:26 UTC with no Retry-After header.
The second request began 120.220754 s after the first response. The LPC
host was then stopped. No subsequent request went to that host.

The [public EPT index](index.json) returned two Mat-Su projects. Only
AK_MatSuBorough_B1_2019 matched. Its manifest identifies the same USGS LAZ
path and only that file overlaps the padded sample box. The other project
(2011) provided no evidence. A different project needs two distinct passing
controls for return, vertical and steep class. DGGS fallback was unnecessary.

The EPT read followed 18 intersecting octree nodes (2,618,063 bytes).
Each was cropped to the padded sample window and deleted. The 3857 horizontal
coordinates were transformed to 26906 for metre distances. No full Mat-Su tile
was fetched. All requests together used 154,855,199 payload bytes. The meter
includes cleanup after each window. Shared caches were retained.

No window reached Part 3. The Anchorage fits have seven stations and
r² 0.33872380773015465. Mat-Su has none. No change to the Sweet Grass
trio or its unresolved affiliation.

## Checks

Run `python -m pytest -q tests/test_ak124.py` offline. Acquisition is separate
in scripts/snowrecon_ak124.py. The existing viewer tests are
`node data/snowrecon_us_ak64/browser.cjs` and `node tests/pilot120_browser.cjs`.
The plan's historical Japan b71_r16 dossier issue is outside scope. The
Weber 117 registry test passed on this base. No registry or workflow edits.
