# MT-O19 alternate triple · 2026-12-31

**Boundary review only.** No new lead or change to tiers, scoring, claims or verdicts. Use the alternate triple as one comparison. The parent card and original footprint are unchanged.

## Pinned inputs and exclusions

The [#489 handoff](https://github.com/Horizon88/land-app/blob/9e90078ae66e7925db957519d8b002d0f516c8e1/data/snowrecon_us_rank_mt55/handoff.json) supplies the exact layout key. Its higher.json records the 92 alternatives, neighbours, exclusions, native 1 m measurements and seven travel distances for the same three lots. The later #489 clarification at 4b600135cc274308fe0115ddb46a0531ea069111 also places the site in boundary review. Confirm the high lot against county and BLM survey records. No source was selected to override another.

At main c3b0e3116c4ee5a0accfa147d7d523030bfa98e0 the v20.58 owner-block handoff had not landed. Count and class remain pending with UsaB. No Weber capacity clearance had landed either. At [#487](https://github.com/Horizon88/land-app/blob/02be61451ab1acbd6f3706e128b1721a41ba8b60/docs/snowrecon_us/weber-blocks/handoff.json) block 2 and the multi-owner comparison are excluded. Revisit blocks 1 and 3 only after UsaC verifies capacity. No Weber lead work in this change.

## Evidence

- [Rule 10](rule10.json) ran first. Exact parcel IDs join to the #489 madison.json comparison against 39 polygons and the three controls. No exact normalized name or full mailing tuple matched. Of 2,416 eligible parcel records, 187 lacked usable identifying fields. No distance substitution. Current DNRC subdivision and survey fields were empty. #445 found no footprint, building or high-value trigger. [#485 Hub evidence](../snowrecon_us_mt_subdiv/hub.json) supplies no usable Montana operating permit boundary. Resolve plat, official boundary, officer and parent gaps before clearance.
- [Title, easements, travel and listings](evidence.json) use the [#475 service list](../snowrecon_us_rank21_30/sources.json). GLO returned 401 previously. Survey intersection counts are map features. MLRS acquisitions and historic sales and USFS exchanges had zero intersecting features. The DNRC exchange notice page returned 200 with no Ravalli text match. That is insufficient to establish title history. The directory returned 200 and its county recorder link returned 404 over HTTPS. Deeds, reservations, exchanges and listing status remain unknown. No match within 250 m in the dated repository sources. The maximum mapped easement share is 0% across NCED, Montana and PAD-US 4.0.
- [Approach](approach.json) follows TIGER 2025 from the parcel road contact to MDT C000203N, winter priority 1. The first 16,241.50146694703 m have unknown winter service. Only the terminal segment matches the cited MDT service. The county public maintenance layer lies within 12 m of 5,749.082932699178 m of the approach and supplies no winter schedule. Empty parcel intervals mean unresolved crossings. No right inferred. The routed start and the #489 terrain base differ. The 2,379.6458864299407 m terrain link and the road approach cannot be added to infer a continuous route.
- The [Ravalli addendum](ravalli.md) incorporates the earlier road packet. The [single draft](edmund.md) folds Iron valuation and road rights into the previous recorder item. Nothing was sent.

## Replay

From repository root use an empty SG_WORK scratch directory with PYTHONPATH set to scripts:data/snowrecon_us_sweetgrass_rule10:data/snowrecon_us_mt_cadastral. Run screen_alt.py, evidence.py, approach.py, verify_route.py and render_alt.py in order. Tests use the pinned Git objects. Run pytest on test_alt.py, Node on browser.cjs and sort.cjs, and the existing Sweet Grass cards.cjs. The ordering test reads the ten Madison exclusions from the #489 fixture because that branch has not landed on this base.

Disk started at 46 GiB free. A later df sample showed 48,123,836 KiB available. Guard 5 GiB, meter 2,862,089 bytes of 2 GiB, scratch 252 KiB. Shared tiles preserved.
