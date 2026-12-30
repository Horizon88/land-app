# Montana extended search

[Open Plot Swipe](../../index.html#snowrecon-owner-windows) · [Public results](layouts.json) · [Window audit](../../../data/snowrecon_owner_windows.json) · [Per-lot ledger](../../../data/snowrecon_owner_windows.tsv.gz) · [Other states](../../../data/snowrecon_block_sources.md)

This extends the [13-site search](../owner-blocks/README.md) to 139 overlapping Montana search windows. The survey starts with 231,973 distinct DNRC parcels that have a usable private-candidate classification, identifying field and polygon outside the tribal exclusions. It follows 2,068 more lots beyond the combined starting windows and keeps a separate comparison ring. The 17,826 multi-lot components range up to 210 parcels. Matching normalized recorded names are evidence only. Neither title nor legal use is verified.

## Lidar findings

|Layout type|Pass|Steep terrain review|Fail|Unverified|Boundary review|Public exclusion|
|---|---:|---:|---:|---:|---:|---:|
|Matching|1|0|6|3|11|3|
|Mixed|1|1|4|0|2|0|
|Single|1|0|2|2|2|1|

All three passing layouts share ground with previously identified sites. No discretion result. Three candidates lacked a verified R0 floor. Two lacked USGS lidar products. Plot Swipe shows the 16 measured layouts, including failures. A 1 m lidar source on a 3 m analysis grid yielded the following alternatives.

* Matching Meagher triple 47169401101010000, 47169607101010000 and 47169618101010000 has 510.2837772717585 m above the floor and a 192.2021484375 m return. The first search already had a shorter two-lot option on this land. The state easement map intersects 9.20 m².
* Mixed Broadwater pair 43169518301010000 and 43169519101010000 has 495.89990234375 m above the floor and a 279.1904296875 m return. The easement and exchange layers show no overlap. The second lot appears in earlier passes.
* The Madison single is a replay on mapped resort land. See Existing use below.

## Which pairs were at risk?

|Candidate pairs touching at least one window|Total|Over 200 ha with at least 20 m shared edge|No window with both centroids|Either|
|---|---:|---:|---:|---:|
|Matching|47,881|10,100|1,700|10,919|
|Mixed|311,654|10,357|4,095|13,608|

These are counterfactual search filters applied to a broader candidate pool before terrain and public-boundary checks. A pair can hit both filters. Window counts overlap and must not be summed. The original screens had other thresholds and did not save every rejected geometry. Counts of confirmed lost ski sites cannot be inferred from this table.

## Selection and evidence

The starting windows cover SW Montana, the central Montana backup, Garnet, Swan and Big Belts, Big Belt seams, the Montana Clearwater grid, Red Lodge, wave 2, the Panhandle, Bitterroot and Silver Bow. Historical fits and center fits order candidates. Where windows overlap, ordering uses the lowest available fit. Extensions outside the windows use the nearest window. Silver Bow uses the lowest verified historical plot fit and Bitterroot the published reference. A final layout needs its own R0 fit.

All 234,041 starting and matching extension lots entered as singles. The ordering pass evaluated 94,304 matching-name combinations and 320,059 mixed pairs, including neighbors outside the original boxes. A high point can anchor a connected three-, four- or five-lot option even when a lower access lot alone falls short of the floor. The coarse 3DEP grid estimates extrema, 25–35° and 15–25° cell counts and ≥35° exposure. TIGER proximity is the minimum over the entire layout. An individual road or height miss does not eliminate a lot from a group. The counts in ordered show the first reason for deprioritizing each layout. These are not R0 failures.

The 1,844 high-lot alternatives remaining after ordering were reduced to a non-overlapping sample of 24 matching layouts, eight mixed pairs and eight singles. Ordering favors one to three lots, proximity to USFS land, vertical above the floor and both upper and gentler terrain. Exact repeats of the first search are omitted. The shortlist is limited and may miss better layouts within a block. A missing 10 m sample is recorded separately. Only the shortlist received detailed public-land review.

Public overlap is measured separately against PAD-US and Montana public land. Every disputed strip is removed. A conflict deeper than 5 m or disconnected from the boundary is withheld. State public coverage of at least 95% excludes the layout. The audit retains every overlap's area, maximum depth and bounds in UTM 12N. The state easement and Montana Land Reliance layers are incomplete. The USFS East Crazy exchange polygons indicate mapped footprint only. A zero is not evidence of unrestricted title. Access rights, winter access, actual use and sale status are unknown.

## Existing use

The ski-area cross-check compares both connected-parcel decks with 19 [OpenStreetMap](https://www.openstreetmap.org/copyright) resort outlines in the Montana controls cache. [Overlap measurements](ski-areas.json) list way IDs and percentages of the clipped parcel union. These are spatial warnings only. The control map is incomplete, and overlapping ski-area polygons can double-count ground.

* Madison County single 25033610101010000 already appeared in Clearwater. About 79.87% overlaps the mapped Yellowstone Club. Plot Swipe retains its original ID.
* Mixed pair 25042535101010000 and 25042536101010000 has 829.679931640625 m above the snow line and a 195.72607421875 m return. Its 155.73506473629436 m sustained run puts it in steep terrain review. It overlaps the Big Sky Resort outline by 97.10%. Both easement layers show overlap.

## Reading the ledger

The gzipped TSV records parcel ID, ordinal component (zero means no identified multi-lot component), role and stage. It retains raw coarse extrema and road distance in metres plus counts of coarse cells above the ordering floor by slope band. Empty numeric fields indicate missing measurements. Component ordinals have no meaning across surveys. Query exclusions with a valid parcel ID are listed. Invalid identifiers are counted only in batch_counts, which can overlap across batches. Stage describes participation in the shortlist, never a standalone ruling on a member parcel.

Run python scripts/snowrecon_owner_windows.py in empty scratch with the original US source caches available. It uses the five GiB free-space guard. Live service responses can change. The comparison field is discarded in memory. Only parcel geometry, IDs and group membership survive the cadastral acquisition. Run python scripts/check_owner_windows.py, python -m pytest tests/test_owner_windows.py and node tests/owner_blocks_browser.cjs --windows to check the results.
