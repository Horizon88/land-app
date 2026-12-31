# Washington follow-ups and western ranks 331–400

Checked 2026-12-31 against the frozen b9b95575 ranking. No new lead, tier, score or lidar claim. Unknown ownership, deed limits, easements, winter access and sale status remain unknown wherever the existing evidence does not establish them. Getting-there distances accompany each site and layout.

## Washington follow-ups

The county comparison reproduced the rank 277 ledger from #520 (27 lots, seven eligible). The native pixel hashes and mosaic match that run. Using the same floor, **no_no_overlap_layout_clears**. See [klickitat.json](klickitat.json) for all seven lots against PAD-US, BLM SMA and Washington DNR managed land. Only PAD-US exceeded 5 m, on 03111900000100 (19.24278917306373 m) and 03111900000200 (20.97134133099463 m).

Removing those lots left eight connected alternatives including stand-alone neighbours. Seven lack complete coverage. Only 03113011000100 had all required cells. Its return was 19.463623046875 m, short by 130.536376953125 m, with zero vertical above floor and zero capacity. Trimming the original footprint removes 1084.9089098713002 m² and still leaves 1320679 of 1727471 required cells missing. This comparison requires a survey and cannot qualify.

[Chelan](chelan.json) ranks 262, 295, 302, 312 and 313 remain pending. The one retry after eight seconds of backoff timed out at atlas.co.chelan.wa.us. Both attempts were on 2026-12-31. Grouping and resort status remain unresolved. Retry closed for this round.

## New ranks

[Ranking](ranking.json) covers 39 sites. Alaska 350 is separate. Rank 375 is citation only. See FSE-309-WA-180C68A6D254C193 in [the prior lidar audit](../../docs/snowrecon_us/lidar-ept.json), missing all 1118612 required cells.

[Site evidence](sites.json) records GHCN USS stations within 60 km. Nineteen sites lack six stations, 15 more miss r² ≥ 0.4 and five qualify for terrain work. Of 341 sets, 81 measured failures, six boundary reviews, one pending lidar result and 253 four- or five-lot reserves are retained. The original five-lot comparison remains measured. No measured set qualifies for 5 m discretion.

| Rank | Ledger | Sets | Finding |
|---|---:|---:|---|
|332|18|29|18 failures and 11 reserves. RP39N06E206600 + RP39N06E210001 improves the original 83.05712890625 m return to 136.39404296875 m, short by 13.60595703125 m.|
|347|17|5|Four sets exceed 5 m at 18.030728157642336 m. 04103400000800 lacks all 450897 cells. The 59 OR Western D23 point-cloud tiles are from a different project. No fill.|
|353|26|300|58 failures and 242 reserves. RP07N05E010050 alone ties the original five lots at 116.7381591796875 m, short by 33.2618408203125 m.|
|362|9|4|8340004 alone and with 8340013 each return 249.7474365234375 m but yield zero vertical above floor and zero days. All four centroid fits give 2525.5500784998967 m with n=6 and r² 0.43829356797299823. Both sets containing 8340011 exceed 5 m on PAD-US (29.56192436695599 m) and SMA (30.59407885678628 m). 8340021 touches at a corner.|
|387|11|3|Grouping unknown. Three failures. 15162223002 returns 64.342041015625 m, short by 85.657958984375 m.|

[Adjacency](adjacency.json) covers 232 same-state pairs. Only ranks 358 and 399 share an edge (4426.76589089549 m). The four lots span three recorded blocks. The union has one station and none of the 15 subsets has more than one.

## Resort and development checks

The operating map triggered review for 25 sites within 20 km. Elko was also checked. Both lots at rank 384 intersect the operating footprint at 0 m. **Not a lead: resort or club land.** The card sorts last. This finding establishes map overlap only. Ownership remains unknown.

The map cannot establish clearance. The other 38 remain unresolved. Six state IRS extracts support exact club comparisons in memory. Missing names or mailing tuples leave comparisons incomplete. Public zoning and subdivision responses are recorded where available. Kittitas timed out. Wyoming 339 is 14847.204665115256 m from the nearest mapped operation. Its two subdivision layers returned zero and four intersections respectively. The second supplied object IDs only, so affiliation is unknown. Its 12 stations yield r² 0.24143898742212988.

Positive improvement assessments appear at ranks 360 (221924340000), 366 (241923000100), 367 (12S32E01000) and 387 (15162221001). Missing assessment data cannot establish vacant land.

## Verification

[Sources](sources.json) logs independent acquisition runs in bytes. Rank 332 used 642043624, 347 used 44738715, 353 used 1297817390, 362 used 790451221 and 387 used 402883465. Follow-ups and shared review used 262400157 combined. The minimum recorded free space was 13537300480 bytes. Shared tiles were preserved.

Run from the repository root with the SnowRecon GIS and Playwright environments. The Python publisher consumes staged acquisition files under INLAND_WORK. Offline checks use the committed evidence and do not repeat the county retry.

```sh
node tests/rank66_replay.cjs --check
python -m pytest -q tests/test_rank66.py
node tests/rank66_browser.cjs
```

The browser check visits all 45 cards at 390 and 1280 px, including Keep, Pass and saved pins.
