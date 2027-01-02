# Wyoming access and terrain review · 2 January 2027

**No new lead or discretion result.** Two native windows remain unresolved. The survey layer in Plot Swipe has 48 unranked targets. The first follows Carbon A’s approach.

## Carbon A

The outcome remains `report_ready_with_stated_unknowns`. [Seven segments](carbon.json) separate the 213.84014163389713 m connector, five sections of the 6,617.415088855175 m track and a 1.54475702914558 m map gap. The archived 4,986.568890823059 m is the direct distance to county linework. The reconstructed stop reproduces it within 0.00001 m and the track matches all 137 vertices by count and the archive by length.

* The WYDOT ELRS and classification linework (“ML”) and county inventory (“County Road”) reach the vicinity of the far end. Neither establishes public dedication across the track. Road rights, jurisdiction and winter maintenance remain unknown on all seven segments.
* The current chain clears “WYO_StateLand” by at least 39.124 m and the BLM “BLM_Natl_MLRS_LUA_ROW” cases by 466.670 m. The 312.7524492248758 m state-board intersection concerns the earlier 3,668.0020327779043 m approach. The active state layer intersects that earlier line for 314.77071634173166 m. Neither overlay establishes easement terms.
* The “Land and Lease Map Viewer” and one EDW check failed to respond. County resolution lookup returned 404. Prior GLO 401 and Medicine Bow–Routt MVUM and winter-index 403 responses stand. No authoritative static sheet was established. Federal road status, title and winter use remain unknown, with `terms_unknown` for easements. [Source keys](sources.json) reference zero-based [requests](disk.json). The earlier #805 and #813 records are unchanged.

## Wyoming search

[Traces](ends.json) cover Absaroka 41–46 and Wyoming and Salt River 41–53. Twelve cross one verified grouping, five cross different groups and two have unverified identity. Crossings retain uncovered lengths. [Batch 3](batch.json) preserves the archived ranks 33–48 and their 23 lots. Its original qualification is inventory metadata. Use [layouts](layouts.json) for current dispositions.

The 2026 parcel export supplied [43 contact inventories](neighbors.json). Group equality required both identity and mailing matches in memory. Only anonymous comparisons survive. The search used positive shared edges including both two-edge triples. [47 lot overlays](cuts.json) apply the permitted-footprint rule per source before union. We retained narrow overlaps and split multipart results. Of 48 initial layouts, one was already covered (28191510000900) and 12 split into 28 components, six of which lacked the full layout. Of 57 individual fits, seven lacked a valid floor and none had five stations. No snow-mask exclusion or clipping.

[50 coarse estimates](coarse.json) include 24 below shortlist, nine without a connected descent, three short on upper terrain and 14 for review. No forest corner reached native review. [Two additions](selection.json) had zero route length and no demonstrated need for road or capacity. Their shifted floors cannot qualify the sites. The remaining 12 windows went to native review. The earlier five-station replay, Teton near misses and frozen Carbon layouts were outside the new search.

## Native results

[Ten complete measurements](native.json) use USGS 1 m data and the #689 stop sweep on the 3 m analysis grid. The longest returns illustrate the start and road checks.

| Lot | Return | Start relative to own floor | Mapped road |
| --- | ---: | ---: | ---: |
| 27191910001300 | 158.762939453125 m | −44.793415355125035 m | 367.754 m |
| 09510401916001 | 147.838623046875 m | −26.956 m | 3,585.024 m |

The first lot has 48 road-reachable stops meeting the return threshold and 38 within 5 m below it. None starts at the floor or higher. The second misses by 2.161376953125 m. The other eight returns are below 97 m. No steepness exclusion was used. The ledger includes steep share, longest sustained section, route clearance, exposure and capacity. TIGER distances are to mapped lines within the search window. The empty local road window for 16480401970001 was expanded to 0.125°.

After two TNM gateway timeouts, the fallback searched six regional USGS project inventories. Components 1 and 4 of 43020320001300 have no matching tile there. Wider coverage remains unknown. [Earlier attempts](prior_attempt.json) preserve an interrupted transfer and the original road and stop checks. Repeated complete grids matched the original hashes. The range meter calls both coarse and native range reads “native”. [Coarse tile events](tiles.json) include an invalid sparse file discarded before a clean reread.

No terrain-clear site triggered a full affiliation or title investigation. [Operating proximity and parcel flags](flags.json) are preliminary. A missing footprint is unknown. Lot 13820430000600 has a mapped building and exceeds the million-dollar threshold. Rule 10 remains unresolved. [Travel](travel.json) uses the surveyed footprints or crossed lots. No new reported or picked plot, photo or registry change.

## Verification

The 70-fit calibration matches #819 byte for byte. Sweet Grass first, north and west remain together at 2236.420707153126 m floor, 482.558837890625 m return and 804.4054647218741 m vertical with steep review. West is centroid-only for the selected route. Yellowstone Club stays excluded. Sweet Grass and Adams control remain unresolved.

The archived JSON supports offline reproduction of the cards with report128.py and checks with test_wy128.py and tests/wy128_browser.cjs. Collection scripts record separate stages and require local caches and marked scratch. The Carbon chain uses chain128.rebuild, ledger and old_chain. The layout pass uses layout128.screen then components. The fallback index uses index128.index then discover. Survey preparation precedes report128.introduce. Do not replay live lookups to test the report.
