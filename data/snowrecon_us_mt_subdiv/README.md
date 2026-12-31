# Montana, Utah and Washington follow-up · 2026-12-31

**Sweet Grass remains unresolved.** No candidate has been promoted. No shared scoring, verdict, claim or tier changed. [One batched draft](edmund.md) remains unsent.

## Montana

[All 19 lots](montana.json) come from [#483](../snowrecon_us_mt_cadastral/match.json), including Base + East and the separate benchmark trio. The DNRC subdivision field was empty on every lot. Six had a survey reference. The reference itself was discarded. There was no recorded subdivision to match against a resort or to use for counts, building share and median acres. These measures remain null. An empty field cannot establish plat clearance. On a new nonempty value the replay stops for cohort and resort review before publication. A resort subdivision requires both a recorded subdivision and a resort link.

The three Yellowstone Club controls remain excluded through #483 exact matches. None of the 16 candidate parcels matched that comparison. Confirm subdivision records, corporate affiliations and operating boundaries for every unresolved layout.

[USFS Hub searches](hub.json) found no usable off-EDW operating permit polygon service for Montana. The worldwide resort layer supplies points. The approximate ski boundaries cover Utah. Special-use proposals in California and Alaska cannot answer the Montana question. Both EDW hosts timed out in [#477](../../docs/snowrecon_us/sweetgrass-rule10/review.json). No eligible dataset was available to clip to 100 km. Distance, inside and within-5-metre results are unknown. The proposed 5 km substitution remains unapplied.

## Utah

[Iron evidence](iron.json) uses #481 at 30a6e13abec18d181f073304287514fe5bd263bc. The parent has one geometry record and the D-0342 IDs each have three. Union all parts per ID. Travel uses #322 from each layout's own geometry. Both layouts remain ownership unverified. The recorder and assessor returned 403 in #481 and were not retried.

- Three IDs returned 159.043212890625 m. Two returned 149.173095703125 m, 0.826904296875 m short, discretion only. [Terrain source](../../docs/snowrecon_us/rank-w-mt-ut/UT-IRON-D-0316-0319-0000.json).
- One MLRS historic sales feature intersects the parent. Zero acquisition, USFS exchange, SITLA Dingell or Recreation intersections. The GLO search returned 401 in [#475](../snowrecon_us_rank21_30/sources.json). Survey hits count map features. Patent and deed terms remain unknown. NCED, UGRC and PAD-US 4.0 map 0% easement coverage on both layouts. Recorded restrictions require confirmation.
- Both [2025 TIGER gaps](crossings.json) are zero. No intervening segments to apportion. Five and seven Iron County master road features touch the two- and three-ID layouts respectively. The county layer records jurisdiction. Two UDOT priority features were in each 0.02° buffered box and zero intersected either layout. Legal access and winter service remain unknown.
- #445 flags the parent at $1,136,363. Repeated assessment rows are evaluated separately and never summed. No mapped structure or matching listing in the dated sources within 250 m. Sale and resort affiliation remain unknown.

[Weber](weber.json) has three blocks across the three-ID route. It received no lead diligence. Separate same-owner layouts and updated Iron verification await UsaC v20.55, absent at main 6cb0c7f1ed1fbca538c3c084640e6fecd313a1e0.

## Washington

[All 75 extensions](wa.json) use #478 at ab86cda5937f055cd44e7bf9c4d59bcc2362697a. No Washington service calls. All 15 Snohomish extensions have a 139.5 m return, 10.5 m short. Eight also include a 778.5669425685808 m overlap. Narrow clipped overlaps retain their depths. Each of 60 Lewis alternatives records its own missing and required cell counts. All 75 retain the seven original travel fields.

## Replay and budget

From the repo root set SG_WORK to an empty private scratch folder and PYTHONPATH to scripts:data/snowrecon_us_sweetgrass_rule10:data/snowrecon_us_mt_cadastral. Use the existing travel caches and pinned git objects. Run montana.py, roads.py, iron.py, winter.py, triage.py and panels.py in order, then pytest on test_followup.py and Node on browser.cjs and ../snowrecon_us_sweetgrass_rule10/cards.cjs. The historical catalog results require human review if availability changes.

The run started with 52 GiB free. A later df sample showed 47,171,012 KiB available. The 5 GiB guard and 2 GiB meter covered acquisitions. The meter recorded 38,132,803 bytes. Scratch measured 34 MiB. Shared tiles preserved.
