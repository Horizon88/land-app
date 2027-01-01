# Cache and Summit · 1 January 2027

[Phone cards](../../docs/snowrecon_us/ut112/index.html) · [Neighbour trials, access, travel and all 44 comparisons](ledger.md)

Both pairs remain held under `rule10_unresolved_free_sources_exhausted`. This describes the available free checks and their limits. Missing mail, incomplete joins, inaccessible filings and uncertain permit coverage cannot resolve indirect control. No tier or ranking change. M1 on, M1b and #411 off.

## Source index for the comparison table

Each observation keeps the area, county and ordinal from [the incomplete reference pool](../ut111/comparisons.json). The [entity and full-mail checks](../ut111/controls.json) remain independent of the pair-level land-use tests. No fresh source supplied a missing tuple. A confirmed operating exhibit covering either lot would exclude the entire pair regardless of the reference parcel or overlap size. A nearby feature alone cannot establish ownership.

### A · land use

[Cache layers](Cache.json) cover [Cache planning](https://www.cachecounty.gov/pz/) and [Weber planning](https://www.webercountyutah.gov/planning/). Both Cache lots are FR40. No subdivision, zoning overlay, easement entry or restriction flag identified. No matching approved plat surfaced. [Named boundaries](boundaries.json) separate the Powder Mountain boundary (4,090.711146414828 m away) from the broad South Cache context and a ranch polygon in the same KMZ. Both broader polygons overlap the pair. Neither identifies an operating area or a controlled parcel by ID. Control of the ranch remains unknown.

[Whisper Ridge](whisper.json) overlaps 16-012-0004 by 5.262657634433708 m² against SGID. Its recorded key differs. Current county parcel and county zoning boundaries both touch with zero area. This legacy planning shape remains a warning. It is neither verified as an operating exhibit nor dismissed under the public-land allowance.

Weber returned 34 agreements, none touching. The resort-related [agreement](weber.json) is 21,193.182280466808 m away. No extractable text. [Local OCR](ocr.json) checked all 81 pages and found no pair ID, with substantial text on only 30. Incomplete OCR cannot rule out inclusion. [Cache notices](CacheNotices.json) and [Summit notices](SummitNotices.json) record searches separately. Only explicit empty responses are interpretable as empty. A missing link is inconclusive.

### B · filings and permits

Utah ski polygons within 25 km of Cache include Powder Mountain and Nordic Valley. No listed parent identified. Snowbasin at 25,870.244084873826 m remains in the comparison pool. For Park City the listed parent is relevant. [EDGAR full-text](../ut108/sources.json) and Utah corporations previously returned HTTP 403. No retry or bypass. The [forest project index](https://www.fs.usda.gov/r04/uinta-wasatch-cache/projects) returned HTTP 403 and [USFS EDW](https://apps.fs.usda.gov/arcx/rest/services/EDW) timed out connecting. [Cache](permit.json) and [Summit](summitPermit.json) record public permit-layer and catalog checks. Coverage is unverified. Polygon absence cannot establish a permit distance.

### C · geometry

[OpenSkiMap operating extracts](../ut108/sources.json) and Utah ski area polygons are measured in EPSG:32612 against each original lot. See [Cache](Cache.json) and [Summit](Summit.json) for full precision. No operating run, lift or area contact found. Official permit proximity remains unknown.

## Cache · five extensions

[Shared edges](contacts.json) consolidate the 17 original observations by parcel, including multipart 16-015-0002. One export for both sides. Name and full mailing tuple must both match in memory. Each positive same-block edge was tested separately with both originals. Independent PAD-US fee, SMA and Utah masks via #668 found zero overlap on all five. The [original pair](../ut94/review.json) stays available regardless of capacity or steepness changes. Each USGS 1 m mosaic has a native window record and own floor. Stop enumeration uses the #689 3 m replay. Terrain diagnostics only. [Third-lot flags](flags.json) show zero Microsoft footprint overlap and missing building square footage. Four totals trigger high value. Density comparison is unavailable here.

[Private segment](../ut111/winter.json) and [onward road](approach.json) use separate 12 m alignment checks. TIGER was retraced from the supported stop, not the older footprint access point. Reprojection gives 627.4230621216986 m. Retain the original connector measurement. Roundoff at the terminal segment is below a nanometre. Neither a mapped road nor plow alignment grants rights or confirms winter service. [Title and easements](../ut94/review.json) are mapped screens only. The county open-space layer supplements NCED, UGRC and PAD-US. No route clipped. [Sale snapshots](sale.json) are limited to repo coverage.

## Summit · gap unresolved

[Current and future zoning](summitPlans.json) returned no resort or planned-unit signal. No approved plat or applicable master agreement surfaced in the Summit subdivision, planning catalog and notice checks. Utah maps place Deer Valley and Park City beyond 25 km. The geographically closer operating features remain screened separately.

[SGID and alternate parcels](gap.json) disagree. TaxParcels has no positive intersection. The other editions assign parts to CD-728 and CD-727 or provide no usable identity. The state-only public indication conflicts with SMA and PAD-US. Do not combine editions to bridge missing land. The retained CD-727 geometry remains disconnected. No legal or winter inference.

## Reproduction

Use [the prior environment](../ut111/README.md) with data/ut112 added to PYTHONPATH and a fresh .west/nv90 marked ut112-scratch. Run maps112.py Cache, boundary112.py, whisper112.py, plans112.py Cache and doc112.py (compile scan.swift into scratch as scan on macOS). Run block112.py, flags112.py, road112.py and sale112.py. Then run maps112.py Summit, plans112.py Summit and summit112.py. Use the prior calibration and MT96 replay commands. Run report112.py finish once to write the [meter](disk.json) and remove marked scratch. Offline checks use python -m pytest data/ut112 data/ut111 data/ut110 and node tests/ut112_browser.cjs.
