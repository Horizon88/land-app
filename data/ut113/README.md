# Utah · 1 January 2027

[Phone cards](../../docs/snowrecon_us/ut113/index.html) · [Native results](ledger.md) · [Full queue](queue.json) · [Freeze and reopening conditions](freeze.json)

## Cache and Summit · free checks closed

Both packages remain **rule10_unresolved_free_sources_exhausted**. The [20 Cache and 24 Summit observations](../ut112/ledger.md) retain their dispositions. No new document identifies a reference parcel or establishes an operating boundary over either original lot. Zero observations rescored. Ownership control, indirect interests and leased operating terrain are separate unknowns. Only a new free source listed in the freeze record would reopen them.

|Cache source|Operator terrain overlap (m)|Evidence|
|---|---:|---|
|[Whisper Ridge planning layer](../ut112/Cache.json)|Unknown|[Remeasured](whisper.json) SGID area 5.262657634433708 m² on 16-012-0004. Depth 0.006830186113715274 m × width 0.0068298473878320234 m. Different parcel key. County current parcels and zoning both touch with 0 m² overlap.|
|[Operating areas, runs and lifts](../ut112/Cache.json)|0 mapped|Nearest separations 4431.109114377868, 2803.137643096774 and 2789.884179677134 m respectively. OpenSkiMap can flag a conflict only.|
|[Public terrain pages](pages.json) and [alternate pages](packets.json)|Unknown|TLS failed at both Whisper Ridge Utah hosts. No authenticated terrain map identified at the other domain.|
|[County agendas](archive.json) and [individual packets](documents.json)|Unknown|No applicable polygon or pair ID found in searchable text. Coverage incomplete.|

The legacy sliver is consistent with a parcel edge discrepancy. It remains a trigger. No public-land tolerance applies to an operating boundary. A lease alone would not prove ownership. Published operating terrain containing either parcel would independently trigger exclusion.

The [relative agenda link](agenda.json) returned 404. The Cache meeting index supplied the working January 7 agenda and December 15 council packet. The Weber January 5 packet mentions Powder Mountain on pages 40–41, separate from its conditional-use text. [Page checks](powder.json) found no Cache County, Whisper Ridge or boundary reference there. The December 10 scan had no extractable text on 412 pages. These checks cannot rule out an unindexed or image-only exhibit. No paid or restricted index queried.

[Cache package](../../docs/snowrecon_us/report-ready/cache-16-012-0001-16-012-0004.md) retains 7.8635120197044115 modeled days with 16-011-0002. [Summit](../../docs/snowrecon_us/report-ready/summit-cd728-729.md) retains its unresolved 89.14694877777191 m gap.

## Utah band · one recurring Wasatch result

From [#692](../ut110/population.json) take only the 1,183 in-band keys. Remove 23 prior searches (including the Summit triple), ten ownership-unverified rows, five multi-owner assemblies, three historical singles and one resort exclusion. The 1,141 remaining contiguity-only layouts are diagnostic footprints. Rank by minimum absolute gap to the applicable threshold in metres, then by county and sorted parcel key. The first 435 tie at 0.350341796875 m short. Replay 30 and retain 1,111 queued. The common single 00-0009-9692 is excluded as a standalone replay.

[1 m source windows](grid.json) cover all required cells. One shared aligned USGS mosaic is storage only. Each layout is masked independently with its own fit and native pixel hash, then evaluated with #689 on the 3 m bilinear grid. No union result is attributed to a site. The [earlier layouts](../snowrecon_us_blocks_ut_nv_id/layouts.json) recorded 149.649658203125 m. This replay gives 149.646240234375 m, a 0.00341796875 m difference. The cause is unconfirmed. Keep both figures. The mapped gap of 147.90903044181556 m is from the return stop, unlike the old footprint distance of zero. Neither grants rights or confirms winter service.

Across 2,885,656 layout endpoints, none reached 150 m. The 0.353759765625 m miss is numerically within 5 m. No verified connected holding, no qualifying 150 m stop and no promotion. Prior cat and return traces avoided sustained steep terrain. Current avalanche exposure remains unresolved. There is no road or capacity discretion. Seven [travel fields](../snowrecon_us_blocks_ut_nv_id/travel.json) are carried by exact key. No Rule 7 clearance inferred.

[Internal pairs](blocks.json) cover all 435 combinations. [External contacts](ring.json) use the same SGID export and precision with a 1 cm diagnostic margin. A polygon overlap alone cannot supply a positive shared edge. The common parcel has zero positive edges. No additions qualify. The [historical Wasatch layer](https://services3.arcgis.com/Zia6VWQ4RxQ1tr9G/arcgis/rest/services/WasatchCo_Parcels_Q42022/FeatureServer/74) gave no exact or alternate key and no unique mutual 99% spatial join for the 30 lots. [External positive-edge keys](external.json) also lack a match. One external edge on 00-0003-2610 measures 24.10139526260382 m without a usable parcel key. Its block remains unknown. The county MapServer timed out connecting. Comparisons run in memory only. No shared identity inferred from missing fields.

PAD-US, SMA and Utah each show zero public intersection per lot under #668. After the full state query failed with code 400, the cached Utah ownership polygons supplied complete coverage. [Assessment flags](flags.json) include 23 lots with building indicators, 27 with subdivision fields and five high totals. Density comparison unavailable. No resort term in subdivision fields does not establish clearance. Rule 10 remains unresolved.

## Reproduction

Use [#707's environment](../ut112/README.md) with data/ut113 on PYTHONPATH, a fresh .west/nv90 marked ut113-scratch, and the existing shared tiles. Run terrain113, packets113, agenda113, archive113, docs113, powder113 and freeze113. Run prepare113, masks113, blocks113, check113, spatial113, ring113, external113 and run113. The controls use calibrate90 and controls110. Run report113.py finish to export the [meter](disk.json) and remove only marked scratch. Run pytest on data/ut113 and node tests/ut113_browser.cjs offline.
