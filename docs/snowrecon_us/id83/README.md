# Idaho and Cascades · 1 January 2027

[Phone cards](index.html) · [Idaho County dossier](../discretion-id/RP38N14E270010A.md) · [Source checks](sources.json) · [Full measurements](report.json)

Partial coverage. No new candidate or changes to tiers, claims or scores.

## Idaho

Replayed the [#594 measurement](../bitterroot80/report.json) with the identical USGS source, bounds and array hash. All 3,180,852 finite cells were checked against source pixels. The [graph audit](gap.json) independently propagates the lowest reachable elevation from every downhill start on the same 3 m analysis grid. Flat and uphill links cannot increase a downhill return. Neither point contact offers a first edge. The 147.969970703125 m result remains discretion_final.

Rule 10 takes precedence for eligibility. The same recorded entity and complete normalized mailing tuple occur on five nearby parcels intersecting buffered runs. None of these parcels intersects a ski-area polygon. Keep the lot in operating land review after unresolved lots. A run-only match cannot establish affiliation. The timber entity's role is unknown. Intersecting a trail does not prove ownership of a resort. [Footprint counts](screen.json) use county records within the 100 km operating reference, 25 m buffers for line features and the #555 IRS classes. Street including secondary line, city, state and ZIP5 are required. No registry search. This is partial cross-border coverage. The county feeds cannot verify out-of-county corporate relationships. [Named area checks](areas.json) distinguish points from polygons. The nearest named operating polygon checked for the Idaho County lot was Montana Snowbowl at 66083.30501497858 m. Unnamed mapped terrain is much nearer.

Blaine had no operating polygon, name or complete tuple hit in the available records, including the Sun Valley Bald Mountain and Dollar checks. Affiliation remains unknown. The nine-decimal county geometry accounts for sub-millimetre differences from [the earlier intersections](../bitterroot80/retry.json). No same-entity edge among 5, 4 and 9 neighbours respectively. The three independent 1 m returns were 84.8564453125, 72.167236328125 and 60.357177734375 m. The first two lots remain within 5 m on every layer. The third has a 10.815972813851857 m PAD-US depth and remains boundary review. [All cuts](boundaries.json) precede the individual footprint fits.

## Cascades

Merged #572 and #578 path archives, retaining only Cascades paths without prior ledger citations and removing the earlier card IDs. Sorted by archived 10 m return times the calibrated median ratio and selected the next 40 per state. No intersected parcel ID recurs in the 15 #556 cards. The ranking is triage only. [Corridor ledger](corridors.json) includes map triggers and county intersections. Five ski map triggers are on public corridors. Washington had 40 public lines. Oregon had 35 public, three tribal and two Klamath parcel reviews.

[Eight Klamath lots](klamath.json) include both return bases and their neighbours. The other two crossed lots have only 5327.228581973162 of 92914427.48490587 m² and 175.5110881630547 of 1368931.6353838798 m² outside PAD-US public coverage. The county taxlot service has no ownership, mailing or valuation fields. No grouping or affiliation clearance inferred. The two bases produced 87.5467529296875 and 148.27197265625 m on native USGS lidar. The latter is 1.72802734375 m short. Both have zero skiable acres above the local floor. No alternate state DEM was used.

For the five newly measured lots, verify ownership and improvements against assessment records, deed and easement restrictions against title, winter access against road registers and plow schedules, and availability against dated listings before reconsidering. All remain unresolved where the cards lack evidence.

## Replay

Use an empty scratch directory outside the repository and the existing SnowRecon caches. Set SNOW_NEIGHBOUR_WORK to the directory for snowrecon_id83.py controls, then to its new work subdirectory for the remaining commands. From scripts run snowrecon_id83.py separately with root, gap, screen, neighbours, evidence, extra, matched, areas and idaho in order. Run snowrecon_cascades83.py, then snowrecon_id83.py oregon and publish. Each phase uses the previous outputs. The shared module is pinned in [the disk log](run.json). Meter order is calibration, county and lidar work, then Cascades land requests and the Rule 10 recheck. No county packet was sent.
