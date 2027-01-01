# Utah · access from the return stop · 1 January 2027

[Phone cards](../../docs/snowrecon_us/ut111/index.html) · [Crossings and all 44 observations](ledger.md) · [Summit](../../docs/snowrecon_us/report-ready/summit-cd728-729.md) · [Cache](../../docs/snowrecon_us/report-ready/cache-16-012-0001-16-012-0004.md)

**Both pairs remain held.** No claim, promotion, new decision, gate or ranking change. M1 is on. M1b and #411 remain off.

## Rule 10 first

Reconstructed the incomplete reference pools using geometry and join keys only, from the operating OpenSkiMap polygons for Summit and operating runs for Cache. Queried identity fields one parcel at a time. Summit's initial missing-field selector returned 67 Park City and seven Deer Valley observations. The same alternate joins as [#664](../ut101/README.md) remove complete records and false triggers, leaving 19 and five. Four Deer Valley polygons still lack a serial and a unique 99% mutual spatial join. Local row numbers are observation ordinals, never registry IDs or a persistent crosswalk. Cache's [#659 counts](../ut100/cache.json) reproduced nine Powder Mountain and eleven Snowbasin gaps.

|Pair|Incomplete mail with entity checked|No usable entity or mail|No reliable join|Unresolved|
|---|---:|---:|---:|---:|
|Summit|20|0|4|24|
|Cache|14|6|0|20|

No available entity matched. An absent field cannot establish no match. The SGID column is the literal current key check. Eight Weber lookups lack a unique exact key, even though the earlier normalized spatial check found all 20 Cache comparison geometries. SGID LIR does not provide missing identities. See [Summit county layers](../ut101/refs101.py), [Cache and Weber sources](../ut100/cache.json) and [current per-parcel queries](refs111.py).

[County and IRS checks](controls.json) confirm one ranch entity and matching complete mail within each pair. Neither matched the 13,283 Utah IRS records, operating names or the [operator, parent and developer terms](../ut72/affiliation72.py). Indirect control, leases and development LLCs remain unresolved. The Utah Division of Corporations and EDGAR returned 403 previously and were not retried. The [recorder and map page log](pages.json) records two 404s and a Cache landing page without a verified free automated index. No recorder search behind an access wall. Powder Mountain and Snowbasin map pages were reachable. [Summit operator maps](../ut108/sources.json) and OpenSkiMap can flag a location but cannot certify an operating boundary. No owner field, search value or registry number retained.

## Crossing decisions

Use the exact EPSG:32612 connector from [#692](../ut110/stops.json). SGID identifies each intersecting lot. Compare the assessed entity and full normalized mail to the pair in memory. B1 is local to each site. Shared tax details, an agent or mail alone cannot join parcels. No right of passage follows from parcel control, public fee status or a road line.

- **Cache** has private same-owner geometric reach entirely on 16-012-0001. The second lot still supplies capacity. No additional parcel needed.
- **Summit** has a gap of 89.14694877777191 m in SGID. The county shape covers only 0.0014025874912867978 m of that gap. The state calls 8.196807589212955 m public where BLM SMA and PAD-US USFS do not. No bridging. CD-727 matches the historical block but [per-source trims](gap.json) leave 464963.3190785459 m² with zero shared edge to either lot. Retain the remainder as a disconnected observation. The conflicting sections stay unknown for access. The 45.922073935614094 m public end is outside the parcel and does not establish passage. This new overlay supplements the earlier rights chain, which used a different layer split.

[Native replays](replay.json) verified both original window sets, own floors and every #692 stop result without a changed footprint. Seven travel fields and existing same-day title, exchange and easement checks are carried through in the packages. Local sale checks were rerun. [Static winter layers](winter.json) use distance within 12 m of a line. Alignment is not proof of service.

The [three historical singles](singles.json) in #692 are actually two Weber and one Wasatch. All are ownership_unverified for block use. Two Weber single records are complete but the [historical adjacency](../snowrecon_us_blocks_ut_nv_id/adjacency.json) proves only contiguity. No change to a discretion result.

## Reproduction

Use [#692's environment](../ut110/README.md) plus data/ut111. Start with a fresh .west/nv90 marked ut111-scratch. Run source111, refs111 and pages111, then access111 and gap111, replay111, winter111 and singles111. Run data/s2p90/calibrate90.py (last line in calibration.json) and data/ut110/controls110.py. Run report111.py finish to regenerate tables, export the [meter](disk.json) and delete marked scratch. No shared cache deletion. Offline checks use python -m pytest -q data/ut111 data/ut110 and node tests/ut111_browser.cjs.
