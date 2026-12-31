# Utah high country · v20.71

[Open the phone report](../../docs/snowrecon_us/ut71.html) on a static host serving the repository root. This is a separate research inventory. Nothing here writes a claim, changes a score or promotes a layout.

## Outcome

Of 54,989 statewide 2 km nodes, 13,918 qualified. Of 16,803 parcel groups, 436 reached the return table. Three have no pixel centre and 38 have an operating-area trigger. The first 15 eligible anchors produced five complete native 1 m surfaces and ten pending footprints. Three additional pair comparisons reuse those sites. No lead cleared the gates.

* Davis 040570001 + 040580022 reaches 475.3384497180118 m supported vertical and 5.209701494291973 days. The 148.219970703125 m return misses by 1.780029296875 m. Discretion only. Ownership and resort affiliation remain unresolved.
* Cache 16-021-0001 + 16-021-0002 is the verified common-owner combination. Its 144.2626953125 m return misses by 5.7373046875 m, outside discretion.
* Wasatch 00-0010-2470 returns 300.091796875 m. Adding 00-0016-8000 raises capacity from 2.1375148940932878 to 2.238908491255641 days, still insufficient.

## Evidence and limits

1. Decompress the JSON gzip files before parsing. `nodes.json.gz` includes EPSG:32612 coordinates, station membership, n, r² and floor. The mask clips qualifying squares to TIGER 2025 Utah. Each layout independently fits cached USS stations within 60 km, requiring at least six, r² ≥ 0.4 and a numeric floor.
2. `prior.json.gz` cites earlier ledgers including the pinned above-560 set. Stripping county prefixes can conservatively exclude identical local numbers in different counties. Seven prefixed matches were corrected during the run. Their exploratory results are excluded from triage and cards.
3. `ledger.json.gz` accounts for the UGRC private edge inventory. The high-ground shortcut put 12,355 groups on hold using the 1:8 overview maximum with a pixel margin below own floor minus 150 m. This heuristic can miss narrow ridges. It does not establish terrain failure. Mask edges, missing keys and boundary conflicts remain explicit. PAD-US, BLM SMA and Utah land ownership must each satisfy the 5 m rule per lot. Public strips are clipped before measurement.
4. `triage.json.gz` ranks maximum downhill drop across eight-connected 15–25° cells above or at the footprint floor on USGS 1/3″ terrain, then vertical. A second value constrains step grade too. Neither is a pass. `neighbours.json.gz` records contacts and holds. `extensions.json.gz` records 267 alternatives including 244 unverified and 22 multiple-owner combinations. Geometry alone cannot establish common ownership.
5. `cards.json` records native USGS window checks, missing cells and measured routes. Incomplete mosaics stay pending. The #429 Flaming Gorge FEMA HQ QL2 calibration cannot transfer to other projects without two matching controls. No 0.5 m data used. Individual TNM footprints and state indexes were checked. A supplementary statewide TNM inventory request returned HTTP 504.
6. `ski.json` fingerprints operating OpenSkiMap data (© OpenStreetMap contributors, ODbL). Polygons and fallback buffered runs or lifts can flag a conflict only. `flags.json` retains anonymous classes, block numbers and flags. The IRS Utah extract and 77 Powder Mountain references only support comparisons where comparable records exist. Rich TLS failure, Morgan HTTP 403 and Wasatch zoning timeout after retry leave gaps. Missing identity, subdivision, zoning, building or valuation evidence cannot clear Rule 10. Rule 7 title, winter access, easement and sale checks remain unknown pending handoff.

## Replay

Run from the repository root with the SnowRecon geospatial environment plus openpyxl, the shared TIGER, GHCN, OpenSkiMap and travel caches, and a fresh lane scratch directory under .west. Keep shared tiles. Live service changes can alter results. Check disk before acquisition and respect the cumulative meter in run.json.

```sh
set -e
export PYTHONPATH=scripts:data/snowrecon_us_ak64:data/snowrecon_us_mask70:data/ut71
for phase in grid edges retry prior lots dem screen native bound layers compare select71 skimap lidar mosaic measure rings
do
    python "data/ut71/$phase.py"
done
python -c 'from records import audit; audit()'
for phase in options extensions pairs report
do
    python "data/ut71/$phase.py"
done
python -m pytest -q data/ut71/test_ut71.py
node tests/ut71_browser.cjs
```
