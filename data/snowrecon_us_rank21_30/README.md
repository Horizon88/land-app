# US ranks 21–30 · 31 December 2026

**No new lead.** The [ranking replay](ranking.json) uses b9b95575b187de49da99604a61e1e814f9c156b5. Sweet Grass first + north + west remains option 8 of 9 under the leading pair. Five parent cards and the two existing resort reviews get evidence lines only. Published scores, claims and tiers remain unchanged.

## Gap ledger

Each numbered row links to its evidence. “Done” means the question was checked. A gap with a reason remains open. The three cited rows were excluded from new measurements.

| Rank | Adjoining lots | Same owner and forest edge | Parent and best 1 m | Steep terrain and exposure | Exact misses |
|---|---|---|---|---|---|
| 21 | [Done, 10 neighbours](21-ID-Kootenai.json) | [Done, two blocks](21.layouts.json) | [Done on published floor](21.diagnostic.json), fresh fit gap | [Done](21.diagnostic.json) | [Done](21.layouts.json) |
| 23 | Done #416 | Done #416 | [Done #416](../snowrecon_us_block_meagher/47169617101010000+47169618101010000_0.json) | [#416](../snowrecon_us_block_meagher/README.md) | [#416](../snowrecon_us_block_meagher/README.md) |
| 25 | [Done, 10 neighbours](25-MT.json) | [Done](25.layouts.json) | [Done](25.diagnostic.json) | [Done](25.diagnostic.json) | [Done](25.layouts.json) |
| 26 | [#430](../snowrecon_us_blocks_ut_nv_id/adjacency.json) | [#430](../snowrecon_us_blocks_ut_nv_id/corners.json) | [#430](../snowrecon_us_blocks_ut_nv_id/layouts.json) | [#430](../snowrecon_us_blocks_ut_nv_id/sites.json) | [#430](../snowrecon_us_blocks_ut_nv_id/layouts.json) |
| 27 | [Done, 8 neighbours](27-WA.json) | Gap, county business field empty | [Gap, no products](27.windows.json) | Gap, no surface | [Gap, no surface](27.layouts.json) |
| 28 | [#435/#441](../snowrecon_us_ut_blocks_finish/sites.json) | [#435/#441](../snowrecon_us_ut_blocks_finish/README.md) | [#435/#441](../snowrecon_us_ut_blocks_finish/layouts.json) | [#435/#441](../snowrecon_us_ut_blocks_finish/routes.json) | [#435/#441](../snowrecon_us_ut_blocks_finish/layouts.json) |
| 29 | [Done, 10 neighbours](29-MT.json) | [Done](29.layouts.json) | [Done on full footprint](29.diagnostic.json) | [Done](29.diagnostic.json) | [Done](29.layouts.json) |
| 30 | [Done, 8 neighbours](30-MT.json) | [Done](30.layouts.json) | [Gap, partial coverage](30.diagnostic.json) | Gap, incomplete grid | [Done, public overlap](30.layouts.json) |

## Parent and best alternative

| Rank | Parent | Best comparison or stopping reason |
|---|---|---|
| 21 | Four Kootenai lots, 259.71254608540426 m above the published 1319.7895291099082 m floor, 148.89697265625 m return, 3.2926784938333498 days | Terrain discretion only, 1.10302734375 m short. Two corporate blocks. Single 48N01E215000 ties the return but also misses capacity at 1.959046535414374 days. No qualifying same-owner improvement. |
| 25 | Park pair, original 448.2743325063411 m vertical and 213.2430419921875 m return | Retain the existing two-lot terrain result. Its high corner on 49043036101010000 is 2547.969970703125 m elevation, 0.7152441827319886 m from the forest. The second lot reaches the road. No additional lot improves the high corner. |
| 27 | Pierce 0718291000 | Pending lidar and ownership. No road or ownership assumption from adjacent 0718201000. |
| 29 | MT-O139, whole-parcel vertical 222.89765109415225 m, return 96.81103515625 m | 53.18896484375 m short. Public overlap depth 620.418034587347 m removes the parent from every comparison. Reconcile the fee map with the cadastral class. |
| 30 | MT-O184, 322501 of 664264 cells missing | Public overlap depth 6.421400758898095 m, no connected same-owner addition. The available 1810.1165771484375 m edge cell at 1.7123218697989027 m from the forest cannot establish the maximum on missing terrain. |

At rank 21 the earlier [window](../snowrecon_us_lidar_pending_west.json) returned 149.0162353515625 m. The wide mosaic below the current parent gives the exact updated shortfall above. The fresh centroid fit has only five stations. Only the exact parent diagnostic uses the published floor. Public overlap on 48N01E280100 reaches 5.283088533034221 m. Both that parcel and 48N01E211400 trigger the absolute assessment flag. Kootenai did not supply a usable same-class median. The [county layer](21-ID-Kootenai.json) supplied the PINs. The statewide parcel query did not resolve them. IDL State Ownership Surface, PAD-US Fee and BLM SMA provided public masks.

At rank 25 the wide full-footprint diagnostic gives 448.2745766469661 m vertical with unchanged return. The [existing exact sets](../snowrecon_us_neighbour_evidence/layouts.json) supply 18 measurements. The [#416 retries](../snowrecon_us_block_meagher/retries.json) linked to 49043130201010000 cannot override its 6.438246070314042 m overlap. All 13 affected combinations are accounted for. The upper single returns 147.940673828125 m, 2.059326171875 m short. A 4.261080797364116 m boundary overlap on 49034101301010000 stays eligible. Montana Conservation Easements covers 99.99989282362141% and 99.99999999999615% of the two ranked lots. Development likely restricted. Terms unknown. 49043131301010000 has a built-on flag.

## Coverage and controls

| Site | 1 m cells missing with 5 m buffer | Native checks |
|---|---:|---|
| 21 | 0 | [Four contributing tiles, 64 identical cells each](21.controls.json) |
| 25 | 0 | [64 identical](25.controls.json) |
| 27 | 2,658,447 of 2,658,447 | No USGS 1 m product. The [Pierce A20 EPT extent](../snowrecon_us_wa_lpc/results.json) ends at x −13576540 in EPSG:3857, west of the target window starting at −13575615.182266368. Earlier control covered 53928/57600, below 99%. No qualifying per-cell ≤0.5 m evidence. No PDAL surface used. |
| 29 | 0 | [64 identical](29.controls.json) |
| 30 | 322,501 | [Four identical native samples across the UTM seam](30.controls.json). Zero counts mean no verified sample on that tile. Coverage remains incomplete. |

Each windows file records the COGs read, window offsets, mosaic digest and remaining gaps. Comparisons use a 60 m halo, native 1 m cells and the common 3 m analysis grid. Exposure is the #453 D8 terrain proxy above the descent. It cannot establish avalanche safety. A steep warning requires review of both mapped lines. Zero-length corner contacts cannot connect lots. Block numbers apply only within a given ledger. The nearest TIGER road crossing intervals are straight gaps to a mapped road. No public passage or maintenance is presumed from a zero gap.

## Handoffs, title and access

At **9b4ee9263f196cdf0fac0d6aecbef27b242b2c3d**, only [#472](handoff.json) had landed on main among the three assignments. All four Lincoln layouts reproduce the seven distances, one corporate block each, zero mapped road gap and no MDT winter service hit in the lot boxes. Verify rights and winter access. The Montana layer covers 50.927469112076544% of the pair adding 56395632101010000 and 34.24161992882012% of the trio. A mapped footprint covers 65.20474294534354 m² on 56357101101010000. [Lot checks](56.checks.json) · [Layout evidence](access.json). Carry forward B at d76150e20ff6ee8ce6ad216826bef2aaafe0ae99 and C at aab759b6db46de7a7008d10f75cb99288b004585. No Oregon addition landed at this pin.

[Travel](travel.json) covers all 55 comparisons. Numbered checks files cover the parents and connected additions in Idaho and Montana. See [source receipts](sources.json) and [dated listing search](sale.json). Zero direct matches within 250 m. Sale status remains unknown. PLSS sections and exchange intersections are geographic leads only. GLO returned 401. Deeds, exchange terms and recorded passage remain unverified. State exchange notices could not establish parcel terms. IDL’s exchange page was unavailable. Kootenai recorder link pending verification after the county homepage returned 404. No operating affiliation clearance. Four unsent county packets cover the additions. None duplicates a #461 county.

## Resort affiliation

[Oregon active businesses](oregon.json) · [Outcome by lot](rule10.json) · [Unsent decision request](edmund.md). Sixteen names from the pinned #451 Oregon comparison returned one exact active candidate registration. No match on any of five lots, including both accounts for 1610000001011. The DIAL timed out on some lookups. The final run retained completed matches and retried the remaining timeout. An exact name, entity-of-record relationship or full principal or mailing address including unit can match. An agent alone cannot. Officers are unavailable. Unmatched business aliases, parents and operating boundaries remain open. Proximity has no approval to clear either site.

The [Nevada download page](https://www.nvsos.gov/online-services/data-download) redirected once to the state login on December 31. Its notice requires ORION sign-in and purchase for business reports. No login, order or registry download.

## Replay

Run from the repository root with the existing SnowRecon environment and PYTHONPATH=scripts. Run replay.cjs and compare stdout to ranking.json. Run test_review.py with pytest and browser.cjs with Node. The browser test checks the seven cards at 390 and 1280 px with Keep, Pass and comment pins after reload.

For a new acquisition run adjacent.py, windows.py, land.py, control.py 21 25 29 30, measure.py 21 25 27 29 30, diagnostics.py, evidence.py, follow.py, oregon.py and cards.py in order. Use oregon.py --resume for an interrupted same-date comparison. Use the shared offline snow and access caches, including openpyxl and pypdf. Verify the Nevada notice separately. The disk check showed 58 GiB at lane start and 61 GiB before scratch cleanup. Terrain and parcel requests recorded 238581769 bytes, land 46622487, Oregon 257017029 and diligence 10002305, totalling 552223590 bytes against 2 GiB. Browser navigation and Git traffic are separate. No shared tile removal, NRCS requests or workflow dispatch.
