# Eastern Oregon national forest corners · 1 January 2027

[Phone cards](index.html) · [Ranking](ranking.json) · [Layout decisions](layouts.json) · [Source hashes, disk and counts](summary.json)

**Partial coverage. No new lead.** All 24 layouts fell below the calibrated 10 m screening threshold of 161.17188752764642 m. None advanced to native terrain. The longest coarse return, [08S35VE00700](index.html#edge-08S35VE00700), measured 148.4800157373479 m. Its shortfall against 150 m was 1.5199842626520876 m, but the public overlap reached 91.30580993241264 m deep and the upper check yielded 0 m. The 5 m discretion rule requires a single miss on verified native terrain.

## Inventory

| County | Source features | Within 5 m of USFS | Highest cell within 5 m | At least five stations | Missing window |
|---|---:|---:|---:|---:|---:|
| Baker | 16,722 | 1,200 | 353 | 349 | 0 |
| Grant | 8,768 | 1,427 | 253 | 246 | 494 |
| Umatilla | 45,660 | 783 | 205 | 205 | 64 |
| Union | 15,034 | 517 | 172 | 172 | 0 |
| Wallowa | 8,610 | 964 | 323 | 131 | 0 |
| Total | 94,794 | 4,891 | 1,306 | 1,103 | 558 |

All five [#625 county unions](../union90/coverage.json) matched their pinned geometry hashes. They supply the private search extent. The public county services supplied individual tax-lot geometry in EPSG:5070. Forest proximity uses the PAD-US 4.0 fee layer managed by USFS. The Oregon adapter uses the forest-edge script's polygon and elevation routines on the clipped remainder of each source feature. These are map observations. Title remains unverified.

Of 4,891 initial contacts, 762 had no positive private area and 56 lost forest proximity after clipping. [Other results](other.json) retain 558 incomplete cached windows, 147 remainders without a pixel center and 2,062 highest cells beyond 5 m. Terrain reads used windows of six cached 1/3 arc-second tiles. Tied highest cells use the nearest to forest. Coverage gaps remain open.

[Corner records](corners.json) retain 1,306 features under 1,272 distinct county and parcel keys, including clipped slivers and repeated identifiers. Each points to its own zero-based entry in [the adjacency ledger](contacts.json). The ledger has 11,878 directed contacts across 1,416 records, including same-record extensions. Positive shared boundary length is required for connectivity. Point contacts, gaps and tax-contact similarity cannot join lots. Station counts at the highest cell retained 1,103 features and skipped 203 before ownership and terrain decisions. Seven exclusions sort last, including Wallowa 204905-6400 from [#638](../private90/summary.json).

## Grant County layouts

Only Grant exposed the recorded field used by [#587](../ranges79/index.html). Comparisons ran in memory. Umatilla has mailing data only. Baker, Union and Wallowa lack verified recorded fields. Unresolved ownership, duplicate keys and public records cannot enter the ranking. A comparison group number identifies matching records within this run only.

Of the Grant corners, 90 had a unique private record and a usable provisional floor. Each seed keeps the largest connected private area of up to three same-record lots. Identical sets retain the highest product of area and signed height above the provisional floor. This yields 86 distinct combinations. The top 20 include 12 above and eight below their provisional floors. Every connected subset containing a selected corner through five lots was checked separately. Smaller options remain in the ledger.

The 24 layouts span 23 lots. The [per-lot checks](lots.json) split PAD-US fee, state trust and BLM SMA. Width and depth must each be at most 5 m on each source. Seventeen layouts exceeded that allowance. Three more had fragmented remainders. Of the four connected layouts inside the allowance, the largest coarse return was 100.92518570880407 m. Each comparison uses its own clipped footprint, unmasked elevation halo, S2-P, an upper diagnostic on the best available path and the Grant TIGER road layer. No path met the calibrated threshold to enter the formal S3 shortlist. No USGS 1 m or DOGAMI measurement was warranted. DOGAMI would require two independent matching controls per project.

[Operating checks](operating.json) found Anthony Lakes and Ferguson Ridge operating and Spout Springs abandoned. Operating-area intersections or proximity within 5 m exclude. Nearby mapped runs or lifts trigger review. Oregon IRS comparisons and available Grant zoning, improvement and value fields cannot clear corporate ties or built-out subdivisions. A positive improvement value flags possible construction. High value starts at $1 million. Null means unknown. Travel distances in km cover seven destinations. Deed and swap limits, easements, winter rights, sale status and unresolved affiliations require verification before pursuit.

## Earlier cases

[Closure ledger](closure.json) carries all 293 remaining King County entries as manual adjacency holds because the county layer lacks a recorded-owner field. Lewis and Pierce remain pending_lidar_final. Lemhi, Cassia and Big Hole retain [#655](../id98/README.md) outcomes. Harney has no R0 floor. Alaska and Colorado were outside this run. Earlier references appear on 522 corner records. The [16 five-station footprints](../coverage88/five.json) remain near misses. No scoring, tier or claim edits.

## Replay

Use a fresh SNOW_NEIGHBOUR_WORK directory. Keep the shared #625 union cache and original DEM tiles available. Copy the existing calibration inputs into its cal subdirectory, then run from the repository root.

```sh
PYTHONPATH=scripts:data/gate76d:data/s2p90 python -c 'import os, calibrate90 as c; c.cal.W=c.Path(os.environ["SNOW_NEIGHBOUR_WORK"])/"cal"; c.cal.DOC=c.cal.W; c.run()' > "$SNOW_NEIGHBOUR_WORK/cal.log"
python scripts/snowrecon_eor100.py
python -m pytest -q tests/test_eor100.py tests/test_search_gate2.py tests/test_warners96.py::test_controls data/s2p90/test_private.py data/gate76d/test_module.py
node tests/eor100_browser.cjs
```

S2 0105f964 and S2-P a8a61903 were hash checked. CAL-SG-YC with M1 reproduced the Sweet Grass trio in both modes, 2236.420707153126 m floor, 482.558837890625 m return and 804.4054647218741 m vertical, steep review. Yellowstone Club remained excluded and last. Meter 399,446,770 bytes. Minimum sampled free space 26,572,947,456 bytes. The disk log records both scratch cleanups.
