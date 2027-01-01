# Ruby, Cache and the Utah private return screen

[Phone cards](../../docs/snowrecon_us/ut92/index.html) · [Ledger](review.json) · [Disk checks](disk.json)

No pass, lead, new claim, score or tier change. [Ruby 6510019](../../docs/snowrecon_us/discretion-nv/ruby-6510019.md) stays in steep terrain review. Both mapped alternatives avoid sustained steep terrain. None of five neighbours shared the recorded entity. Operating limits, control and winter access remain unresolved.

[Cache's three earlier layouts](../../docs/snowrecon_us/discretion-ut/cache-entity-steep.md) also remain unresolved. The old aggregate lacked identifiers for the incomplete comparisons. One repeat across 590 records gave 567 complete comparisons with no match. The remaining 23 are marked not_checked by host and position, with 11 each at Weber Snowbasin and Weber Powder Mountain and one at Cache Powder Mountain. UGRC lacked the missing fields. Official limits and ultimate control remain open after the SOS 403. The manual packets are unsent.

## Coverage and outcomes

The 18 counties returned 587,364 parcel objects and 583,705 usable identified geometries. The difference of 3,659 includes missing geometry or identifiers. Each window records its private geometry hash, coverage gaps and trust area. The union requires state and SMA private coverage and removes PAD-US fee, other public or tribal land and SITLA. Trust parcels can be neighbours only. The San Juan assessor field lookup failed with KeyError and remains unknown.

| Group | S1 | Screened | Empty private input | Pending | Private origins | S2-P kept | S3 | Distinct ends | Checked | Native layouts | Near | #612 checked / native |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Wasatch / Bear River |263|235|28|0|26834829|723613|171381|1526|40|14|1|40 / 13|
| Uintas |385|130|99|156|4718668|45243|11216|294|40|1|2|40 / 0|
| Wasatch Plateau / Tushars / Markagunt-Aquarius |625|59|160|406|1651351|37300|3379|29|29|0|0|40 / 0|
| La Sal / Abajo |466|13|238|215|129689|2626|1150|17|17|0|0|40 / 0|

The 2 GiB budget prioritised Wasatch / Bear River and the Uintas. Of 1,739 windows, 437 were screened, 525 lacked private input and 777 await terrain. Pending and empty windows cannot support negative regional conclusions. Window groups use the core centre for the Summit split. Corridor assignments use the actual trace and nearby counties. Keep one trace per terminal, up to 40 per group, then sort exclusions last. The private constraint applies to the 10 m return. S3 can use the surrounding unmasked terrain including a 1 km halo. S4 uses each layout's own footprint.

126 traces led to 28 new anchors, three same-entity additions and 225 contact observations. Of 37 layouts, 10 lack an R0 floor, six need boundary review, four await native slots and two narrowly miss the floor fit. Fifteen native 1 m measurements yielded eight reviews, one near miss and six failures. No 0.5 m substitution. The seven Cache reviews and the unverified Morgan single remain diagnostics. Seven operating references and 13,283 Utah IRS records cannot establish ultimate control or official boundaries.

* Cache 16-012-0001 reaches 2.7098682610334865 days alone. Adding 16-012-0004 gives 269.721435546875 m return, 373.3207696807067 m above floor and 6.1481242730061645 days. Both have conflicting building records and high assessments. The four Cache lots share a 2154.1252752411683 m floor with 19 stations and r² 0.7534695046240664 against 0.4.
* Morgan 00-0002-8207 gives 222.494140625 m return and 4.183946765326694 days. Ownership is unverified. No grouping or promotion.
* Summit CD-724 and SSF-223-A-1 have r² 0.3969292035945447 and 0.3957364623052029 against 0.4. Both remain visible.

## Prior work and reproduction

Prior Utah lots are cited without remeasurement through [UT71](../ut71/), [citations](../gate74d/citations.json), [lots](../gate74d/lots.json), [gate76d](../gate76d/), [nv78](../nv78/), [ut81](../ut81/), [ut85](../ut85/), [ut88](../ut88/) and [nv90](../nv90/). These cover #406, #429, #430, #435, #441, #473, #481, #487, #496, #506, #515, #524, #536, #551, #555, #571, #576, #584, #596, #612, #619 and #627. The Weber rank 57, pair and 220060005, Wasatch, Powder Mountain and Cache 16-014-0002 block exclusions carry forward, including all 30 Cache combinations.

Use the [nv91](../nv91/) environment with data/ut92 appended to PYTHONPATH. Run from the repository root with isolated .west/nv90 scratch and existing shared terrain and public layers. For offline verification run python -m pytest -q data/ut92 and node tests/ut92_browser.cjs. The shared module is pinned to a8a6190304bbed36aa25f69bd970aec3e0c485b7. Both calibration modes retain the Sweet Grass trio with 2236.420707153126 m floor, 482.558837890625 m return and 804.4054647218741 m vertical under steep review. Yellowstone Club sorts last. All 70 lower-48 hashes match.

Acquisition order for a fresh run, using the Python scripts in this directory, was ruby92, adjacent92, ops92, title92, zone92, build92, cache92, index92, geom92, recover92 (Davis split batch), union92 base, union92, terrain92, more92, coverage92, search92, select92, lots92, native92, retry92, targets92 and cacheblock92. After native acquisition, north92 used remaining budget for Uinta cores, followed by search92, select92 and publish92. For exact comparison restrict terrain to screened window indices in review.json and compare dem_sha256 and source_sha256 before ranking. Concurrent transfers and changes to public services can otherwise change coverage. Identity and mailing comparisons stay in memory. The run transferred 2,064,443,649 bytes across 2,357 attempts. Minimum preflight free space was 11,111,084,032 bytes. No pause was triggered.
