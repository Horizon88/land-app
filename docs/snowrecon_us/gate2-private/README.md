# Private bases near national forest

This follow-up reads #567's partial archive in descending median-adjusted return order. It retains the original survey limits. It does not establish a regional negative. No search module edits, tier changes or claims.

## Wyoming

The top 40 drops range from 685.683349609375 to 489.870849609375 m. Each cadastral query returned records without verified ownership. The independent PAD-US fee intersection covers all 56,692.160133741 m of these paths, including 46,479.204153662555 m managed by USFS. Lengths sum routes and can repeat segments.

Of 17,153 archived terminals, 17,090 fall on mapped public land. We checked parcels for all 63 remaining paths, starting with 17 high paths in separate 1 km cells near national forest. Fourteen distinct private anchors surfaced. Twelve fail PAD-US overlap. One has a 3,486.4406629705054 m forest gap and one has a 39.422476424767865 m SMA overlap width. No Wyoming block qualified for lidar. An adjoining lot's BLM query returned HTTP 500. It remains pending. No public endpoint outside the top 40 received a half-length parcel check in this follow-up.

## Montana

After setting aside earlier covered paths and the original shortlist, the supplemental search considers bases outside mapped public land within 1 km of USFS. It takes the highest-ranked endpoint per 1 km EPSG 5070 cell, then the first 35 of 1,315 occupied cells. The 1 km filter sets search priority only. Parcel eligibility uses the 5 m rule. Lower-ranked cells remain open.

Each private anchor contains the base or at least half the route. We compare normalized identities in memory, grow through eligible neighbours and check adjoining lots again for three-lot options. Every member needs a USFS edge within 5 m on both PAD-US and SMA, and overlap depth and width at most 5 m on every checked source. Forest gaps use the clipped parcel where eligible. The original footprint gap is also recorded. Point contacts and disconnected components cannot bridge a gap. Where one continuous component includes area in every member, we measure that component and list detached fragments separately.

The 40 layouts include two #567 citations. The native USGS windows support 12 complete measurements. The #549 pipeline uses the shared 3 m route grid derived from 1 m and native exposure checks. Three five-station fits have terrain evidence only. The 146.2911376953125 m return misses by 3.7088623046875 m and also misses snow vertical by 107.4048103670898 m. It cannot use single-gate discretion.

Lot 28233514101020000 lacks 167,996 required cells. A footprint query found only the same Phase 4 USGS product. The three listed state projects are inventory intersections only. Powell failed the existing two-control check in data/snowrecon_us_rank_mt61/deerlodge.json. No accepted two-control replacement was established here.

## Park County comparison

The pair and trio repeat layouts in [the earlier corner comparison](../fs-edge/mt-corners/FSE-13-MT-40F05849CEF88824.json). The clipped site floor is 2,099.119466321784 m versus 2,182.043907871801 m previously. The different raster windows and clipped footprints yielded 8.0657958984375 m more return and 82.91809389376704 m more supported vertical. The precise contribution of each input was not isolated. The pair suffices. Adding the third lot gives the same return, supported vertical and capacity. Both routes avoid sustained steep sections. The 201 m steep run remains a warning.

The [original pair's due diligence](../top-leads/FSE-13-MT-40F05849CEF88824.json) and the corner ledger's exact-layout easement percentages are context. The current checks use the #477 cadastral comparison including the Yellowstone Club controls, operating ski area proximity, Montana IRS categories, cadastral subdivision flags and improved property flags. High value means at least three times the median per acre among sampled lots with values. No separate county zoning clearance is inferred. Neither layout is a new lead. The improved parcel remains flagged. Deed, exchange, legal and winter access and sale status remain unknown.

## Replay

Use a fresh .west/wy74 under the existing project cache setup. The staged commands share a single transfer meter. Remote records and downloads can change. The publisher checks this run's outcomes before publication.

```
python scripts/snowrecon_gate2_private.py wy rank extra remaining evidence
python scripts/snowrecon_gate2_private.py seeds rings expand rings boundary select
python scripts/snowrecon_gate2_private.py extensions rings boundary select travel
python scripts/snowrecon_gate2_private.py acquire measure backup
python scripts/snowrecon_gate2_private.py cad screen publish
python -m pytest -q tests/test_search_gate2.py tests/test_regate74.py tests/test_gate2_private.py
NODE_PATH=.west/node_modules node tests/gate2_private_browser.cjs
```
