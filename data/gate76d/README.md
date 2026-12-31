# SnowRecon v20.76 · Returns and station coverage

[Phone report](../../docs/snowrecon_us/gate76d.html) · [Comparison](comparison.json) · [Coverage and meters](summary.json) · [Remaining windows](remaining.json)

The worktree started at #571 and moved onto 57a967a04e118177e4816c3e129939ffc2cb98fb after #571 merged. Published tiers, scores, claims and rankings are unchanged. No candidate is promoted. M1 is enabled by default. The 517 records form a review queue. Rules 7, 9 and 10 still apply before any lead.

## Shared module

**Alaska.** The station inventory used by the ordinary footprint fit filters out Alaska through its configured state list. The separate AK-0 inventory already contains the reviewed NOAA join. For US points north of 50° the module joins those 37 eligible USS records by triplet, preserving inventory order. Kenai uses the usable EPSG:3338 polygons transformed to WGS84, then the Alaska inventory's 60 km distance function. The 1,281 station lists, n, r² and floors agree exactly with the independent GHCN diagnostics in #571. The [before](before.json) and [after](after.json) files contain SHA-256 hashes of the complete fit serialized in field order at 70 recorded lower-48 centroids, including Sweet Grass. Every byte matched.

All [Kenai options](kenai.json.gz) remain AK-0 unverified and pending lidar. The [USGS query](catalog.json) found no 1 m product. The [Alaska catalog](dggs.json) found projects 2 and 185 in the envelope but no lidar DTM intersecting the union of the 241 usable lot footprints with 5 m buffers. No IfSAR substitution or AWDB request.

**Steep terrain.** The keyword discretion_with_steep_review defaults to true. Positive Rule 10 matches, floor holds, incomplete native data and public-boundary holds still take precedence. With both routes clear and mapped transport, a second evaluation omits only the sustained-steep penalty. The existing discretion logic must then return discretion. A second numerical miss, missing evidence, a shortfall above 5 m or no supported ski area cannot qualify. The original gates stay intact.

The comparison scans 4,281 tracked JSON, GeoJSON and JSONL files including gzip archives at the base. It retains 577 records with the complete numeric gate vector, a steep miss and exactly one eligible shortfall no greater than 5 m. Of those, 517 change from raw fail to discretion_with_steep_review in a terrain-only comparison. Another 60 remain on hold. Six match operating resort or private club land in the Montana block screen. These exclusions appear last with the matching lots and original terrain reasons. Each entry identifies its source path and unrounded shortfall. Repeated measurements and different floor fits are intentional. A single property can have multiple records. Older evidence without a complete gate vector cannot be reconstructed. This comparison does not establish current land eligibility or alter any prior decision.

Sweet Grass was checked on the cached grid in both modes. The first, north and west lots surface together at a 2236.420707153126 m floor, 482.558837890625 m return and 804.4054647218741 m supported vertical. The lower return endpoint remains admissible. Yellowstone Club is excluded and sorted last.

## Utah additions and Rule 7 handoff

[Contacts, fits and replays](anchors.json) · [Davis sources](davis.json) · [Maps](../../docs/snowrecon_us/ut72.html) · [Mapped evidence](../ut72/mapped.json) · [Value checks](../ut72/value.json)

| Layout | Own floor, m | 1 m return, m | Shortfall, m | Review |
|---|---:|---:|---:|---|
| Davis 040570001 + 040580022 | 2209.165456531988 | 148.219970703125 | 1.780029296875 | Discretion with steep warning in the review queue |
| Add 040580021 | 2209.165456531988 | 148.219970703125 | 1.780029296875 | No return gain |
| Add 040590001 | 2249.368111141132 | Unknown | Unknown | 553,913 missing native cells |
| Cache 16-021-0001 + 16-021-0002 | 2154.1252752411683 | 144.2626953125 | 5.7373046875 | Outside discretion |
| Add 16-022-0008 | — | — | — | Point contact only, 0 m shared edge |

* Davis requery confirmed ten neighbours including four private contacts. 040580011 touches at a point. 040560001 has public widths 40.99519440495165 m on PAD-US, 41.9409313788567 m on SMA and 39.97437165182981 m on the Utah layer. The two connected extensions above are geometry tests only. UGRC and the county layers lack comparable identities. The public Davis application parcel endpoint returned HTTP 403. The OpenSkiMap operating data showed no intersection. Without a comparable cadastral tuple the 13,283 IRS records and #481 resort references cannot establish or exclude affiliation. Ownership, parent links and Rule 10 remain unresolved.
* Cache has 19 contacts. The anonymous block check leaves only the original connected pair. Reuse the [#562 comparison](../ut72/affiliation.json). [#555 Cache 669](../../docs/snowrecon_us/us72/cache.json) is a separate eight-lot ranch-entity block. Its non-club exempt match and unresolved permit boundary stand. No repeat affiliation search.
* Check high valuation on 040570001 and both Cache lots. Resolve the conflicting improvement indicators on Cache 16-021-0001. The original pairs have zero mapped easement overlap across PAD-US, Utah and NCED. Recorded terms, deed or exchange restrictions, legal winter access, plowing to the site and current availability remain unknown. Extensions require independent diligence. Routes are modeled. Seven travel distances are retained per reported layout.
* [New same-owner contacts](extensions.json) include Weber 160080007 + 160090003 with 164.32325324136212 m shared edge and 801,890 cells missing, and Cache 11-095-0015 + 11-015-0001 with 146.7129735497869 m shared edge and 7.332454367096609 m PAD-US overlap on the anchor. The original singles remain visible. [Native checks](2-native.json) include three Salt Lake layouts and the Weber single. Two catalog timeouts for Salt Lake 31044000010000 were resolved using the archived USGS project keys.

## Nevada and the window queue

Both Ruby catalog retries succeeded. Both native mosaics return 37.56396484375 m. [East Humboldt](nevada.json) was checked with a 1,200 m catalog buffer and the three aligned 1 m projects. The [direct inventory](seams.json) confirmed the same three sources across 15 project directories. Each layout containing 8340014 still lacks 113,341 required cells inside the footprint and 5 m halo. No 10 m fill. Ownership remains unverified.

All 3,805 scheduled cores have terrain results, up from 355. The 614 additional parcel probes returned without query errors. Among 72 new anchors, 66 lack an R0 floor, two have unresolved boundaries, three missed the native gates and one needs more lidar.

| Area | Cores | Retained origins | Distinct terminals within cores |
|---|---:|---:|---:|
| Utah | 3,536 | 12,100,162 | 26,054 |
| Nevada | 166 | 4,237,659 | 11,774 |
| Southcentral Alaska | 103 | 2,753,290 | 16,105 |

Numbered windows archives record all attempted cores. Later attempts replace only unscreened windows. Numbered paths archives use #571's cell encoding, median rank and p90 keep rule. The floor applies to uphill terrain only. Probes sample the leading drop in each quadrant when it passes S3, then the top 40 S3 corridors per batch where available. Alaska is terrain documentation only. Numbered lot ledgers carry adjacency, public-layer checks, travel and own fits. Nonmatching or unavailable identities are never grouped. No new lot has complete title, sale, winter access and Rule 10 clearance. Finishing the scheduled terrain grid cannot close a region or establish complete parcel coverage.

## Reproduction

Use the #571 environment and retained shared caches. Add data/gate76d to PYTHONPATH. Before editing, run baseline.py at the base. After editing, run replay.py, calibrate.py and census.py. Use the original ledger files at the recorded base for the comparison. The historical #571 CLI retains its own version guard. For the new lane, run davis.py, anchors.py, follow.py, nevada76.py, seams.py and dggs.py. Live source responses may change.

Compile #567's unmodified scanner as described in [#571](../gate74d/README.md). For each index 0–9 run stream76.py with the index, or batch.py then region.py with the index and query argument followed by pack.py. Run fallback.py 10 for the missing locks and AK, then fallback.py 11 for failed Utah cores. Run parcels76.py per batch in order, native76.py for eligible intersections, extensions76.py for the documented connected additions and summary76.py for totals. Preserve shared tiles. Every run has an independent 2 GiB transfer ceiling and disk checks before acquisitions. Working DEM cores are removed after processing. Test with pytest on this directory and tests/test_search_gate2.py, and node tests/gate76d_browser.cjs.
