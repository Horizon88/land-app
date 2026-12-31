# MT-O19 alternate triple · 2026-12-31

**Boundary review only.** No new lead or change to tiers, scoring, claims or verdicts. Use the alternate triple as one comparison. The parent card and original footprint are unchanged.

## Pinned inputs and exclusions

The [#489 handoff](https://github.com/Horizon88/land-app/blob/9e90078ae66e7925db957519d8b002d0f516c8e1/data/snowrecon_us_rank_mt55/handoff.json) supplies the exact layout key. Its higher.json records the 92 alternatives, neighbours, exclusions, native 1 m measurements and seven travel distances for the same three lots. The later #489 clarification at 4b600135cc274308fe0115ddb46a0531ea069111 also places the site in boundary review. Confirm the high lot against county and BLM survey records. No source was selected to override another.

The [v20.58 ledger](https://github.com/Horizon88/land-app/blob/25fccc25e889b503e0a6417bb82faae57ff99324/data/snowrecon_us_rank_mt58/alternate.json) confirms one recorded block for the triple. Its precise owner type remains unknown. At main c3b0e3116c4ee5a0accfa147d7d523030bfa98e0 there was no Weber capacity clearance. At [#487](https://github.com/Horizon88/land-app/blob/02be61451ab1acbd6f3706e128b1721a41ba8b60/docs/snowrecon_us/weber-blocks/handoff.json) block 2 and the multi-owner comparison are excluded. Revisit blocks 1 and 3 only after UsaC verifies capacity. No Weber lead work in this change.

## High lot 13187115101010000

The [comparison](ring.json) includes all 15 ledger parcels and checks the six contacts missing from the original footprint search. Contact lengths use EPSG 32612. Gross 1 m peaks are relative to the 1907.3879356581638 m R0 floor. Negative values lie below the floor.

| Parcel | DNRC acres | Type and mapped management | Shared edge (m) | Peak (m) | Above floor (m) |
|---|---:|---|---:|---:|---:|
| 13187114101020000 | 320 | Vacant Land, private block, manager unknown | 808.0937028010154 | 2104.703369140625 | 197.31543348246123 |
| 13187114301010000 | 320 | Exempt Property, USFS (federal fee) | 801.5543166308979 | 2216.281982421875 | 308.89404676371123 |
| 13187116101010000 | 640.48 | Exempt Property, USFS (federal fee) | 1617.3886000558637 | 1906.260986328125 | -1.1269493300387694 |
| 13187121101020000 | 80 | Exempt Property, USFS (federal fee) | corner | 1851.9576416015625 | -55.43029405660127 |
| 13187122101010000 | 640 | Exempt Property, USFS (federal fee) | 1601.5448420342627 | 2068.984130859375 | 161.59619520121123 |
| 13187123101010000 | 637.1 | Exempt Property, USFS (federal fee) | corner | 2236.552490234375 | 329.16455457621123 |

PAD-US Fee maps over 95% of each exempt parcel to USFS, including section 16. Exclude these five from private assemblies. All five shared a public identity with parcels in the reference set. This alone cannot establish a resort affiliation. None of the six intersected the 39 mapped areas or triggered building or high-value flags. The vacant parcel had no cadastral match. Rule 10 remains unresolved given incomplete reference records, operating boundaries and corporate evidence.

The vacant parcel shares the recorded block and touches 13187110101010000 only at a corner. After subtracting public land, its 1 m ceiling is 197.31543348246123 m. The 3 m route analysis covers all seven connected one-to-three-lot choices containing it. Four fall short on return. The pair with the high lot and the triple adding 13187110101010000 both give 172.4990234375 m return with clear cat and descent routes, requiring steep terrain review. The triple adding 13187111101020000 instead lacks a clear cat route. The direct four-lot extension in the pinned ledger gives the same return and 7.347139366360379 days. Each measured record includes seven travel distances in km. The other 43 connected four- and five-lot combinations each retain a ceiling and exclusion reason.

Both the high lot (7.01468137438901 m) and added lot (13.880529236869162 m) exceed the 5 m PAD-US width allowance. Every larger combination includes the added lot, so further assembly work stops pending survey. BLM SMA figures are historical measurements. The independent recheck returned HTTP 500. Confirm boundaries and any crossing or lease rights before relying on road contact.

## Evidence

- [Rule 10](rule10.json) ran first. Exact parcel IDs join to the #489 madison.json comparison against 39 polygons and the three controls. No exact normalized name or full mailing tuple matched. Of 2,416 eligible parcel records, 187 lacked usable identifying fields. No distance substitution. Current DNRC subdivision and survey fields were empty. #445 found no footprint, building or high-value trigger. [#485 Hub evidence](../snowrecon_us_mt_subdiv/hub.json) supplies no usable Montana operating permit boundary. Resolve plat, official boundary, officer and parent gaps before clearance.
- [Title, easements, travel and listings](evidence.json) use the [#475 service list](../snowrecon_us_rank21_30/sources.json). GLO returned 401 previously. Survey intersection counts are map features. MLRS acquisitions and historic sales and USFS exchanges had zero intersecting features. The DNRC exchange notice page returned 200 with no Ravalli text match. That is insufficient to establish title history. The directory returned 200 and its county recorder link returned 404 over HTTPS. Deeds, reservations, exchanges and listing status remain unknown. No match within 250 m in the dated repository sources. The maximum mapped easement share is 0% across NCED, Montana and PAD-US 4.0.
- [Approach](approach.json) follows TIGER 2025 from the parcel road contact to MDT C000203N, winter priority 1. The first 16,241.50146694703 m have unknown winter service. Only the terminal segment matches the cited MDT service. The county public maintenance layer lies within 12 m of 5,749.082932699178 m of the approach and supplies no winter schedule. Empty parcel intervals mean unresolved crossings. No right inferred. The routed start and the #489 terrain base differ. The 2,379.6458864299407 m terrain link and the road approach cannot be added to infer a continuous route.
- The [Ravalli addendum](ravalli.md) incorporates the earlier road packet. The [single draft](edmund.md) folds Iron valuation and road rights into the previous recorder item. Nothing was sent.

## Replay

From repository root use an empty SG_WORK scratch directory with PYTHONPATH set to scripts:data/snowrecon_us_sweetgrass_rule10:data/snowrecon_us_mt_cadastral. Run screen_alt.py, evidence.py, approach.py, verify_route.py in order. For the contact comparison run ring.py, then data/snowrecon_us_mt_cadastral/areas.py. Create a check subdirectory under SG_WORK and copy areas and ring there. Run ring_checks.py with SG_WORK pointing to that subdirectory. Restore the original SG_WORK and run compare_ring.py and render_alt.py. Use the cached R0 stations and travel inputs. Tests use the pinned Git objects. Run pytest on test_alt.py, Node on browser.cjs and sort.cjs, and the existing Sweet Grass cards.cjs. The ordering test reads the ten Madison exclusions from the #489 fixture because that branch has not landed on this base.

Disk started at 46 GiB free. A later df sample showed 48,123,836 KiB available. Guard 5 GiB, meter 2,862,089 bytes of 2 GiB, scratch 252 KiB. Shared tiles preserved.

The contact recheck used 248,808,994 metered bytes for parcel and elevation work and 10,724,938 for the separate land and affiliation checks. Scratch occupied 128 MiB with 50 GiB free. All required lidar cells were covered.
