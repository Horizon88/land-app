# Idaho and Washington parcel connections · 1 January 2027

[Open the cards](index.html) · [Sites](sites.json) · [Layouts](layouts.json) · [Layer measurements](layers.json) · [Controls and native grids](summary.json)

This is a partial follow-up to #613. No new candidate, tier, score or claim. A matching county record supports terrain comparisons only. Confirm deed and land-swap terms from recorded instruments, easement limits from the governing agreement, plowing and winter rights from the road authority and access documents, and availability from a current listing. Those checks remain open. Distances in km cover an airstrip, public, airline and major airports, a town and the nearest 50k and 100k population centres.

## Idaho

[County sources and neighbours](idaho.json) cover the three gaps and rank 113. Only a positive shared edge joins parcels. A point, overlap without shared edge, small gap, or tax or mailing contact alone cannot establish a connection. The search retains the original lots separately and enumerates connected subsets of up to five lots containing at least one original lot, including direct matching neighbours. It does not extrapolate beyond this ring.

- Bonner 113 is a multi-owner assemblage. The first two parcels share a record. The third differs. Before grouping, we compared both county owner fields in memory against ten nonpublic record groups intersecting the operating Schweitzer polygon, operating names and the ski/club category in [Idaho IRS data](id-source.json). The closest subject is 4299.147955718383 m from that polygon. No match surfaced. The service lacks a full mailing comparison and affiliation remains unresolved.
- The mixed trio's 3.586675622649543 days is comparison only. The best same-record pair at the 1346.1471695281373 m floor supports 174.03874355780022 m of vertical and a 159.1983642578125 m return. Capacity alone misses by 0.6837322825877776 days. The single with the same return has 2.288355633152222 days. We replayed the exact-set #430 native results against the shared gates. The other pair requires boundary review because RP57N03W024800A reaches 7.481613751430457 m of PAD-US width.
- Boundary's two-lot block and both singles have only four stations. The other Boundary parcel has no private remainder after IDL clipping.
- Benewah has five matching neighbours. Across all 31 anchored layouts the two floors are 1319.7895291099082 and 1326.0500388227629 m. Supported vertical ranges from 279.5774025834871 to 285.83791229634176 m. Each return is 149.014404296875 m. Eight remain discretion cases and 23 also require steep review. See each layout for mapped routes, grade exposure and the slopes above the return.

## Washington

[Top 30](wa.json) · [413 deferred](pending.json) · [TNM recheck](tnm.json) · [Washington IRS source](wa-source.json)

Order follows #600's lowest numeric rank, then parcel key, with unranked cases last. All 30 have operating map checks. The 14 county geometry ledgers cover seven Klickitat sites, five Yakima, one Pierce and one Snohomish. Pierce and Yakima feeds lack verified owner fields. We used Klickitat parcel NAME and Snohomish OWNERNAME, excluding public records from grouping. A matching field is provisional evidence, subject to title verification. King lies outside the first 30. None of its tax-contact matches from #613 carries forward as common ownership.

Sixteen inside the cap remain adjacency_pending. Statewide contacts from #613 are retained separately. Chelan and Kittitas timed out, Lewis returned a web page, Cowlitz failed service validation, two Skagit keys and one Yakima set could not be verified. Retry the host or obtain a public keyed county layer before grouping. Improved value above zero flags possible construction and total assessed value of at least $1 million flags high value. Null indicates missing evidence. No map or tax record clears resort affiliation.

At Klickitat ranks 277 and 306, 16 connected extensions qualified for native inspection. Missing 1 m cells range from 868616 to 3611885. All remain pending_lidar. The two existing Lewis and Pierce holds have no additional USGS product. Four unchanged Washington subsets are listed separately. Boundary and snow holds include exact measurements. No DNR substitution or filled cells.

## Reproduction

Use the pinned SEARCH-GATE-2 module on #613 with the shared public source caches. Set SNOW_NEIGHBOUR_WORK to an empty absolute scratch directory. Run scripts/snowrecon_gaps88.py with the following arguments in order, each line in a separate process. For the first line only, append /ctrl to the scratch path.

```
controls
footprints idaho idclip
wa statewide fallback waclip
plan grid
wag
measure publish
```

The largest connected private remainder determines the footprint. Any individual source width or depth above 5 m holds the entire layout. Only native USGS 1 m windows with zero identity differences and no missing required cells support a terrain decision. No station mask clipping or return-bottom floor test. Steepness is evaluated alongside the cat route and descent. Sweet Grass reproduces 482.558837890625 m return and 804.4054647218741 m supported vertical with steep review. Yellowstone Club stays excluded. Run proximity alone keeps the Idaho County control in operating land review.

The summary logs free bytes, metered acquisition, source hashes and native identity comparisons. Stop acquisitions below 6 GiB free. The combined meter is capped at 2 GiB. Scratch contains no retained owner tuples. The live county services may change.
