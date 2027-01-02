# Iron and Adams · v21.24

**IR01–IR08 · discretion · 0.827 m short · Rule 10 unresolved. No verified lead.** This supersedes the Iron interpretation in #791. The earlier branch is unchanged.

## Original Iron layouts

[Each full SGID footprint](floors.json) was fitted separately after per-source permitted_footprint cuts. Fresh queries by ID and spatial envelope agreed. The first cached D-0342 geometry missed 1,118,076.2668035354 m² and was replaced. The two D-1143 IDs share geometry but have different recorded entities. They are alternatives only.

| D-1143 suffix | D-0342 | Stations | r² | Raw sixth station km | Guarded sixth km | Floor m | Start minus floor m |
|---|---|---:|---:|---:|---:|---:|---:|
| 0000-0000 | absent | 13 | 0.7356551171537811 | 19.98447794169821 | 19.98447794169821 | 2914.5051582308542 | +57.71627731602075 |
| 0001-0000 | absent | 13 | 0.7356551171537811 | 19.98447794169821 | 19.98447794169821 | 2914.5051582308542 | +57.71627731602075 |
| 0000-0000 | centroid_only | 13 | 0.7356551171537811 | 20.168359212833245 | 19.98447794169821 | 2914.5051582308542 | +57.71627731602075 |
| 0001-0000 | centroid_only | 13 | 0.7356551171537811 | 20.168359212833245 | 19.98447794169821 | 2914.5051582308542 | +57.71627731602075 |

The archived start is 2972.221435546875 m. The 149.181396484375 m return misses by 0.818603515625 m. The independent fits agree with the archive. D-0342 carries zero metres of either trace. The pairs already have road reach and 5.092288692154757 days. Neither D-1143 carries the route either. The anchor alone also yields the same floor with 13 stations and sixth station 20.246020427419786 km.

[Ownership](ownership.json) uses two anonymous Iron County services. The public layer lacks ZIPs. We matched serial, geometry, normalized entity and the tax layer's full postal tuple in memory. The [full suffix check](postal.json) confirmed the anchor group. Both D-1143 lots differ from the anchor. All four historic layouts fail same-block verification.

## Alternative block

The [four rings](rings.json) contain 34 contact observations. [Expansion](extensions.json) tested each contact on the matching lots, including zero edges. Three additions directly share positive edges with the anchor. D-0320 has no connection to this group. Its D-0309 and D-0284 contacts remain disconnected. D-0363 is a further ring beyond D-0343, requiring at least four lots from the anchor. It is outside the native cap.

[Layouts](layouts.json) enumerate 14 connected subsets of the original verified group. The eight slots covered the anchor, all three direct pairs and four triples, in increasing size and parcel order. This includes both higher additions and a lower extension via D-0343. [Relief](relief.json) shows D-0342-0000 and D-0342-0001 rise above the archived start. All four additions extend below its end. IR09–14 remain unmeasured. No entire ranch was credited.

[Before and after](blocks.json) and [#689 stops](results.json) show zero gain on every measured extension. All eight return **149.173095703125 m**, short by **0.826904296875 m**, starting 57.71066208164575 m above the guarded floor. This is a separate grid replay, 0.00830078125 m below the archived return. The anchor supplies 4.746506305052561 days. The closest mapped road from the selected stop is 840.0305933062317 m away, with 722.2203438518283 m outside the anchor. Passage is unknown. [Replayed descent](roles.json) stays on the anchor. No addition earned a lower floor. No snow mask or bottom-floor cutoff was applied.

## Resort controls

[Source decisions](rule10.json), [operating geometry](ski.json), [county comparisons](comparison.json), [boundary distances](layers.json) and [document checks](documents.json) retain the scope of each result. Operating geometry triggers a control check. It cannot clear ownership. Neither 60 km permit query returned a polygon. Distance is unknown. Text searches cannot clear unindexed plan maps.

The [full mailing check](mail-check.json) found 11 records matching D-1143-0001-0000 inside or crossing the state ski boundary, plus one matching only through the five-digit ZIP. Entities differ. Under the plan's mailing rule, both affected layouts sort last as **not a lead: resort or club land**. This is a screening exclusion. Legal control is unproven. No other selected lot matched the sampled references. Parent and development affiliation remain unresolved. The anchor has a high-value flag and D-0343 a building flag. Missing values stay unknown.

Adams remains unresolved. All three county rows agree on the entity and postal tuple. Neither subdivision field was populated. No operating footprint overlap or reference match was found. The previous Idaho SOS challenge was respected. No public plat or PUD clearance was established. The review does not change the earlier 13,108.094173913747 m approach or establish access. Title, easements, exchange restrictions, sale and winter service remain unknown. No new plot was reported to Edmund.

## Verification and limits

The [disk log](disk.json) records the requests retained by the meter. A concurrent write interrupted the first acquisition and lost part of its request log. Its exact byte count is unknown. The discarded attempt used less than 100 MiB of requested ranges. A process lock now protects the meter. [Six serial products](tiles.json) in the successful replay supplied [9,523,621 required cells](union.json) with zero missing. A deletion timestamp is the first confirmation after the next header read. The serial reader releases the prior file before opening the next. All scratch was removed. No shared tiles were changed.

Reproduce in a fresh lane directory with the earlier Utah dependencies. Run lane124, refresh124, postal124, expand124, ski124, layers124, control124, verify124, native124, relief124, roles124, decision124 and report124 in order. Run node scripts/dossier_targets.mjs after registering the source. The reports use EPSG:32612 internally for Iron and 32611 for Adams, with WGS84 viewer outlines.

Calibration and guard fixtures match #791 byte for byte. Sweet Grass remains unresolved. M1 is on, M1b and #411 off. The existing Japan b71_r16 stop and Weber 117 alias test remain out of scope.
