# Idaho and Wyoming assembly follow-up

[Open the rejected examples in Plot Swipe](../../index.html#snowrecon-idwy-newsites)

**Zero new pass sites, zero passing combinations at older sites and zero discretion rows.** The deck shows one representative rejection per routed seed (78 cards). The audit covers all 452 distinct combinations, including eight singles. Keep, Pass and map notes use the existing Western US deck.

## Idaho source gaps

The statewide service returned zero records in each of ten counties. Four independent services returned polygons. The 13 selected #221 mask windows yielded 37 records. Franklin returned 19 blank identifiers and Bannock returned two state labels. Owyhee had zero candidate pixels. In Madison, seven of 16 polygons intersected public land and one was multipart. The eight remaining parcel centroids lacked a qualifying R0 fit. The cell-center fit was never substituted. With floor and capacity unverified, all eight singles and 27 combinations independently missed the intermediate return gate. The longest measured return was 97.13961191685826 m.

Bonneville, Caribou, Cassia, Gem, Jefferson and Twin Falls remain source gaps. No conclusions about their parcel feasibility follow. The source ledger includes search URLs, counts, selected fields and ordered field inventories. Each unrequested field name is represented by its SHA-256 digest of the JSON string. No property values from those fields were requested.

## Prior mask rejections

Wave three already measured USFS contact for this pool. This run reconstructs the same 953 distinct masked road or relief rejections and excludes every #240, #246 and #251 assembly member throughout growth. The counts with positive boundary contact at 0, 5, 10 and 20 m were 0, 121, 142 and 214. Only 10 m is used for selection. Of 114 remaining seeds, high-point growth produced 417 distinct assemblies. Return-directed growth produced no additional combinations in this pool. Maximum above-floor vertical was 97.1875 m. No combination met 150 m or came within 5 m.

Assemblies require 20 m of shared parcel edge. High-point growth stops at five parcels and return-directed growth at eight. Both exclude non-private PAD-US overlap and TIGER tribal land. Contact lengths use the buffered fee footprint, not surveyed boundary coincidence. The seed R0 fit is held fixed through growth. Gates use the shared private tracked model. A single qualifying shortfall of at most 5 m with all other gates verified would be shown at full precision as discretion.

## Reproduction

Run `python scripts/snowrecon_idwy_newsites.py check` offline. For a rebuild use `build` with upstream sweep caches and at least 5 GiB free. The script caps its scratch directory at 1.5 GiB. Uncached 3DEP windows are read by range, with no full tile downloads. Use `build --cached-only` to leave missing terrain pending. The published run left no pending terrain. Source and output fingerprints require review when input data change. The plan records tile availability at scan time. The report records disk use, binding gates, county yields and unique results by growth mode. Combinations reached more than once are counted at first discovery.
