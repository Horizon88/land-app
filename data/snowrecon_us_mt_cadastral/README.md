# Montana resort affiliation and handoff evidence · 2026-12-31

**Sweet Grass remains unresolved.** Neither the benchmark trio nor Base + East matched a reference name or complete mailing address. All 16 candidate lots returned no match. All three Yellowstone Club controls matched by exact name and remain excluded. No new clearance, tier change or ranking change follows.

## What the comparison covers

[Per-lot results and membership](match.json) start with the trio, then cover the ranked lots at 1 and 5–9, the chosen Broadwater pair, #470 and the Montana additions at #473. Base + East is the ranked pair in #404. The MT-O79 list is a review scope. Its six applicable measured combinations are separate in [access.json](access.json).

- [Geofabrik Montana, OSM contributors](https://download.geofabrik.de/north-america/us/montana.html), 2026-12-27T21:21:36Z, digest in the results. #477 yielded 39 polygon features for winter sports, piste sites, resorts and ski clubs after excluding abandoned and disused tags. Points and unclosed piste lines were excluded. These tags are operating-area proxies. They can include unrelated resort uses or omit actual operations.
- [Montana DNRC](https://gis.dnrc.mt.gov/arcgis/rest/services/DNRALL/Cadastral/FeatureServer/0) returned 3,217 distinct envelope candidates. Exact geometry or control membership retained 2,416 records. The three pick lots were also included explicitly, so their mapped intersection is left unset. The comparison used 1,668 distinct normalized names and 1,716 distinct name and mailing combinations. Of the records, 187 lacked both usable fields. Of the retained combinations, 36 lacked a complete mailing address.
- Compare full normalized names or all mailing lines, unit, city, state and five-digit ZIP in memory. No distance cutoff, substring or agent match. A shared address warrants review even if the companies differ. No cadastral attributes identifying people or businesses are stored.
- The [#477 query log](../../docs/snowrecon_us/sweetgrass-rule10/review.json) records the official boundary timeouts. Confirm USFS permit and club boundaries, subdivisions, officers and parents including those without local holdings. The 5 km proposal remains unapplied. The state business and records pages at sosmt.gov and biz.sosmt.gov returned HTTP 403. A public ski parent submissions JSON request to data.sec.gov/submissions/ with a project User-Agent returned HTTP 403 on 2026-12-31. Stopped there. No Exhibit 21 search was possible.

## Handoff pin

Main `dd878c5a7a5c8bc2bedee5ad0a0ebb3b6249485a` includes #475 and #477.

- [#470](../snowrecon_us_rank_broadwater_park/handoff.json) supplied four exact pairs. [#473](../../docs/snowrecon_us/rank-w-mt-ut/handoff.json) supplied two additional MT-O79 lots. [#472](../snowrecon_us_rank_nw/handoff.json) contains only the four Lincoln rows already in #475. There are no Oregon additions.
- Deferred until merged at this pin: Weber and Iron ownership (30a6e13abec18d181f073304287514fe5bd263bc, docs/snowrecon_us/ut-verify/handoff.json) and #478's 75 Washington alternatives (ab86cda5937f055cd44e7bf9c4d59bcc2362697a, data/snowrecon_us_wa_ranks/handoff.json, ownership unverified).
- [Checks by lot](checks.json) use the same [services as #475](../snowrecon_us_rank21_30/sources.json). Each layout has one normalized recorded block. MT-O79's class remains unknown. The #445 assessment flags show an improvement on 49025807301010000 and no high-value triggers. The Gallatin and Park pair has 0.14641196202358012% mapped coverage from NCED. The other nine layouts have zero mapped maximum across the three layers. #432 labels describe geometry only.
- GLO returned 401. PLSS section intersections do not establish patents. MLRS historic sales intersect two MT-O79 lots, once each. No acquisition or USFS exchange intersects. The state notice page does not resolve parcel history. Recorder review remains necessary. [Dated listing sources](sale.json) returned no nearby evidence establishing a sale. Availability remains unknown.
- Each layout uses #322 travel from its own geometry. #470 pairs reference exact crossing records. MT-O79 includes straight gaps to 2025 TIGER roads, split at known lot edges. Empty intervals indicate unknown crossings. MDT queries cover each lot's 0.01 degree buffer. No road right or winter service inferred. Four county drafts and [one combined request](edmund.md) remain unsent.

## Replay

From the repository root set SG_WORK to a fresh private scratch directory and PYTHONPATH to scripts:data/snowrecon_us_sweetgrass_rule10. Use the cached Montana extract, PAD-US, TIGER and travel sources. Run areas.py, affiliation.py, diligence.py and cards.py in that order. The endpoint status is the dated observation above. Refresh it separately before a future run. Run pytest on test_cadastral.py, then node on browser.cjs and ../snowrecon_us_sweetgrass_rule10/cards.cjs.

Disk started near 60 GiB free. A later df sample reported 55,456,304 KiB free. Scratch measured 544 KiB. The response meter recorded 21,903,441 bytes including retries, below 2 GiB. Shared tiles were preserved.
