# Land-Hunt Project — AI Handoff Brief

> **Purpose of this file.** Paste it (or link it) into another AI so it can pick up
> this project cold. It explains what the project is, where everything lives, how the
> app and data pipeline work, the current live target, and the rules that must not be
> broken. Everything below is current as of the last commit that touched this file.
> If numbers look stale, regenerate them (see **§6 Refresh**).

---

## 須川 readiness

**HON-SW-3946e2f5 remains on hold.** Four lots in 魚沼市 須川 remain the best
footprint. Under the v2 planning screen the terrain result is discretion.
G02-22 230 cm passes Tohoku v2 (172.0 cm) and fails active v1
(236.36210584218333 cm) by 6.36210584218333 cm. G02-12 at 205 cm also
fails v1 and passes v2. Hokuriku-Shinetsu passes as a diagnostic only.
No policy or live deck change. The direct review link opens a staged report
in Plot Swipe. Story and access registration still await clearance.

**Neighbours.** Keep base lots 1095-1 and 1098-9 with ski-through lots
1098-11 and 1098-12. No clearing, buildings or lifts on ski-through land.
The low point lies on the base, 508.6021885049522 m from the road.
DEM1A relief is 567.1570580085016 m. Return measures 162.71571664046058 m,
median 159.36768470033894 m, p25 137.33823020012505 m, a 2.6617697998749463 m miss.
All five adjoining lots with at least 10 m of shared edge have expansion
checks. Of 262 subsets of up to five lots containing 40-1 or 1087-1,
203 lacked a connected chain of 10 m edges and six lacked a base.
The remaining 53 yielded 20 low points outside the base, two relief stops,
16 weak return bounds, 14 failed returns and one discretion variant.
Adding 1087-1 leaves p25 unchanged and increases road distance to
612.7809761271391 m. Adding 40-1 puts the low point outside the base.
The original and follow-up measurements are separate in the belt sweep JSON.

**Canopy closed · field avalanche review required.** Meta/WRI 1 m imagery
from 2017-07-21 shows 146/146 return pixels under 2 m on the ski-through
section, but only 109/1318 on the cat climb and 106/1010 on the modelled
descent. These traces intersect 1098-12 only. Both upper lots have whole-lot
estimates. Ski-through very likely needs clearing where clearing is prohibited.
A site visit decides. The terrain-only climb and return avoid sustained steep
cells. Above 35° the share is 44.19184676202472% and the longest section
is 102.63961030678932 m. Above the return, 136197 m² exceed 30° with a
206.22034611053297 m run. The tested T-bar fails clearance.

**Beside former 越後アクシオム, land history unknown.** The abandoned point
is 1.7948466645852768 km from the low point. Geofabrik ways, OpenSkiMap
lifts and pistes and GSI photos establish no defensible former boundary.
All nine lots are unmapped against the former footprint. The nearest
operating polygon is 3705.404890441545 m from the four lots. No mapped
buildings or residential overlap. Resort affiliation, subdivision,
assessed value, sale status, winter access and common ownership are unknown.
No grouping before registry lookup. The combined Honshu actions CSV keeps
the existing 月岡 rows and ten unsent 須川 checks. No inquiries were sent.

**Getting there.** Direct distances from the footprint centroid are
30.023445631546075 km to Tanaka Airstrip, 74.9033356235488 km to Niigata
Airport (public, scheduled and major), 7.90297907438117 km to 魚沼市
and 23.542784798598152 km to 長岡市.

**Coarse band.** All 1,350 assemblies were checked. No new site.
DEM1A stopped 896 at relief, 154 at return, 114 at low point and two at
road access. The 184 incomplete assemblies (147 with absent tiles and 37
nodata cases) are listed by town, index and fingerprint for 1 m follow-up.
The 204 root-only coarse flags remain separate. The earlier close-out counts
below describe the original search before this follow-up.

## Honshu close-out

**魚沼市 須川 · HON-SW-3946e2f5 · discretion · steep terrain review · registry hold.**
The four-lot site covers 721747.8068038662 m². Its base uses 1095-1 and
1098-9. The upper ski-through lots are 1098-11 and 1098-12. The measured
low point is 37.28980635145395 N, 139.02028899454004 E. Two five-lot
alternatives share this site. The best three-lot subset measured
133.23161624831283 m at p25, short by 6.76838375168717 m.

DEM1A relief is 567.1570580085016 m. Connected return measures
162.71571664046058 m, median 159.36768470033894 m and p25
137.33823020012505 m. Only p25 misses, by 2.6617697998749463 m.
The low point is on the base, 508.6021885049522 m from a mapped road.
Snow is 230 cm on G02-22 and 205 cm on G02-12. Both pass v2 and fail v1.
The terrain-only cat line (1.7703443712397882 km, maximum 24.988674334287253°)
and a connected return avoid steep cells. Above 35° the share is
44.19184676202472% and the longest sustained section is 102.63961030678932 m.
Above the return, 136197 m² exceed 30° with a 206.22034611053297 m run.
Avalanche exposure needs field review. The tested T-bar fails clearance.

No mapped buildings, residential overlap or ski-area overlap on the four lots.
The nearest mapped operating area, 須原スキー場, is 3705.404890441545 m away.
Resort or club ownership, common ownership, subdivision, assessed value,
winter access and availability are unknown. Keep title and prefectural-forest
checks open. No contact. The card awaits shared inventories
(`story_regen_pending`). Direct centroid distances are 30.0 km to Tanaka
Airstrip, 74.9 km to Niigata Airport (public, scheduled and major), 7.9 km
to 魚沼市 and 23.5 km to 長岡市. See the belt sweep rows for routes,
per-lot checks, every adjoining contact and distances for both alternatives.
Of five distinct neighbours sharing at least 10 m, three have measured
five-lot expansions. The lots at indexes 223712 and 222846 were screened
but their combinations fell outside the saved growth search (shared edges
674.0445988101795 m and 40.970916639717544 m).

**Saved queue.** All 20,145 deferred assemblies across 86 cells were processed
in their original order using 1,168 new DEM1A tiles. Of 44,861 魚沼市 assemblies,
8,206 now lack full DEM1A (previously 4,968), none remain deferred and three
reached discretion at one site. No full pass. The resumed stops were 13,448
weak return bounds, 3,400 low points outside the base, 3,238 incomplete DEMs,
33 failed returns and 23 relief failures, plus the three held variants.

**月岡.** Advisory canopy (Meta/WRI 1 m, imagery 2018-11-04): return 50/1068 sampled pixels under 2 m. Ski-through very likely needs clearing, which is not allowed on 622-1. Site visit decides.
The control remains pass · registry hold, class 0. The visit is unsent.

**Sensitivity.** Additional connected sites with measured medians and p25,
excluding the existing 月岡 and 須川 sites. No gates changed.

| Median m | Fixed p25 140 m | Paired p25 m | Paired extra | Also clear mapped checks | Fully verified | Unresolved paired bounds (assemblies) |
|---|---|---|---|---|---|---|
| 150 | 0 | 140 | 0 | 0 | 0 | 0 |
| 145 | 0 | 135 | 0 | 0 | 0 | 0 |
| 140 | 0 | 130 | 0 | 0 | 0 | 31 |
| 135 | 0 | 125 | 1 | 0 | 0 | 123 |
| 130 | 0 | 120 | 1 | 0 | 0 | 1787 |
| 120 | 0 | 110 | 6 | 5 | 0 | 1970 |

**Open evidence.** See `snowrecon_honshu_closeout.json` for fingerprints,
town counts and locations. One-metre coverage or survey is missing for
36,515 northern AMX and 20,974 belt assemblies. Priorities include 十日町市,
津南町 (5,174/8,907), 白川村 and 飛騨市. The 204 coarse roots and 1,350
coarse assemblies in the 140–145 m band remain unresolved. Retry MOJ 2026
for 山形市 and 19 windows when CKAN recovers (503 at 2026-12-31 02:56:39 UTC).
The 38 arbitrary-coordinate windows need 地積測量図 or survey. 月岡 needs
registry, prefectural forest, plowing and a visit. The snow floor, return
threshold and partial-lot base decisions remain open.

## Original snowbelt root sweep and 月岡 canopy (before the 魚沼市 continuation)

Among DEM1A measurements in 26 pinned Chubu towns, no near miss qualified
for discretion and no assembly passed.
The 12,017 town-cell records include 3,407 qualifying records. We checked whole
numbered lots, including those crossing cell edges. 36,020 eligible base lots
yielded 2,028 roots with at least 145 m of measured DEM5A span including their
first neighbours. The 16-wide search generated 74,894 distinct assemblies of
one to five lots. DEM5A only screened terrain. A weak return bound means five
of the sixteen grids were already below 135 m, enough to rule out discretion.

Coverage is incomplete. **20,145 魚沼市 assemblies reached the 45-minute limit**
and 17,736 assemblies lacked complete DEM1A. Another 1,350 assemblies and 204 roots with DEM5A spans
from 140 m to below 145 m are unresolved near misses. The coarse model
underestimated relief by up to about 4 m in calibration. The remaining
35,663 assemblies stopped at other checks. See `snowrecon_honshu_belt_sweep.json` for indexed assemblies,
root links, missing tile areas, partial screens and deferred roots per cell.
`searched_now` means the lot inventory was checked, even for empty cells.
`searched_before` means a numbered lot in the cell appears in a prior assembly.
The only exact assembly match, 6ed32976 in 魚沼市, reproduced the original
no-DEM stop at 0.5077360277865488 coverage. Six invalid OSM building areas in
the regional extract could not be placed. Resort affiliation, assessed values,
common ownership and rights remain unknown without the relevant records.

**1 m data requests.** Prioritize 十日町市 (3,126/3,772 assemblies incomplete),
白川村 (3,182/3,903) and 飛騨市 (243/246). Resume deferred 魚沼市 indexes
separately. CKAN still returned HTTP 503 on December 31. Other open questions
include coordinate-bearing survey plans, the Honshu snow floor and partial-lot
bases. No changes to admission or snow policy.

**月岡.** The positive control reproduced the pass on 622-2 and 622-1.
Meta/WRI estimates closed canopy across the 622-1 sections of all four
options. On the selected lines, 50 of 1,068 return pixels and 129 of 1,472
climb pixels were below 2 m. The imagery dates to 2018-11-04. This model
cannot establish skiable spacing. Check in person with permission, verify
plowing, and maintain the registry and prefectural-forest holds.
See `snowrecon_tsukioka_canopy.json` and its source manifest for trace lengths,
exact shares and attribution. No inquiries were sent.

## DEM5A triage of AMX DEM gaps

**Decision for Edmund.** Keep DEM1A for admission in Japan. Where 1 m coverage
is absent, use coarse data only to guide further survey. This is a recommendation.
No flag changed. The calibration failed both safeguards, so all 36,515 gap
assemblies are untrusted. No coarse ranking, new lead or card. The earlier AMX
first stops still apply. No inference about ownership or common control.

At 月岡 the measured connected return fell from 165.6226249382113 m to
134.48879486065744 m. The coarse median and lower quartile also missed, at
128.08801331187698 m and 107.58978338884006 m. At 古屋敷 the opposite
happened. The original 144 m display corresponds to 143.57391010092977 m
on replay, compared with 181.08475521322657 m at 5 m. Relief alone hides
both errors. A coarse return cannot justify promoting or rejecting these gaps.

The 20 complete AMX pairs had a mean absolute return difference of
12.513127121259654 m against a 10 m limit. Sort by the existing parcel
fingerprint, starting with all DEM1A relief measurements. Only four of
the first 20 had all five 5 m observations. Their mean absolute error alone
was 7.035412874453328 m. The ledger keeps those 20 including 16 DEM10B-only
cross-checks, and records every subsequent index through the twentieth
complete pair. DEM10B alone contributes no 5 m value. The coarse comparison
uses the native 5 m origin, four quarter-cell offsets (0.25 or 0.75 along
each axis) and a native 10 m cross-check. The fine reference lists the 3 m
reading separately before its usual 16 measurements.

The GSI status audit covered 1,770 z17 tiles. 427 returned 404, 429 had
no-data inside at least one footprint and 914 were covered there. No fetch
errors were recovered. Across assemblies 9,524 gaps were entirely due to
absent tiles, 17,001 to no-data pixels and 9,990 to both. Each share uses
the usable parcel union clipped at native pixel edges and measured in
equal-area metres. Covered area completes the denominator. A 404 describes
the GSI layer only. Other laser survey availability is unknown.

All 90 Iwate stops precede terrain growth. 50 lots were under size, 34
stopped at land use, four at national forest depth and two were ski-through
only. No Iwate lot was lost to a terrain gap. The 月岡 registry and
prefectural-forest holds and unsent checklist remain unchanged.

Run `python3 scripts/snowrecon_honshu_dem5a.py` with `status` for missing
HEAD observations, `classify`, `calibrate --fetch` for missing 10 m controls,
then `publish`. Use `check` on the committed data. The `measure` and `queue`
stages stop at the failed calibration. After replay verification `cleanup`
removes only this run's private calibration files. Shared tiles remain.

## AMX screen and 西和賀 completion

This supersedes the disk stop recorded below. All 788 remaining 西和賀町
assemblies now have a result. DEM1A has gaps on 670. Of the rest, 69 have
insufficient connected relief and 49 fail relief. The apparent 572.46 m
DEM5A span at index 11732 becomes 572.96 m on DEM1A, but the two parts are
67,242.88849586756 m apart. Their individual spans are 1.0200000000000387 m
and 9.840000000000032 m. That elevation difference cannot be skied as one run.
The 7,100 hashes include empty files for GSI 404s. The manifest records
missing pixels per tile and the original disk decision. After hash verification,
removing the 6,852 private files freed 350,833,800 bytes. The post-cleanup
reading was 64,538,820 KiB free. Use
`python3 scripts/snowrecon_honshu_sweep.py resume --town 03366` to replay
the measured rows. Add `--fetch-gsi` only to reacquire and remeasure the
private tiles. Keep shared tiles. The town's original 2026 lot order is fixed.

The 2024-04-18 AMX screen covers all 102 other municipalities in 02/03/05/06.
Of 34,491 town-cell intersections, 1,616 in 40 towns qualify. 北上市 has
3, 奥州市 19 and 一関市 13. None of their 90 numbered lots reached growth.
Across all towns 71,835 distinct numbered lots intersect the qualifying
cells. The ledger uses a town-local zero-based lot index and records
district, number, fude feature ID, area in UTM 54N and mapped development.
A null number is a neighbour excluded from assembly. Counts per cell
distinguish other districts and unnumbered or non-public coordinates.
Do not sum cell counts as unique lots. No registry grouping.

There are 4,959 growing roots and 154,104 distinct assemblies. Edges record
shared metres including point contacts. Growth uses the sweep's 10 m shared
edge, second ring within 300 m, beam of 16 and five-lot ceiling. Each root
lists the numbers generated and kept at each depth. The 42,655 DEM5A
assembly stops leave 111,449 DEM1A attempts. The 3,920 new tiles fit the
6,000 limit. Missing coverage remains unknown. A return bound uses five
weak grids to rule out even discretion. The full test uses sixteen grids.
The mapped building and residential screen cannot establish resort control,
assessed value, winter access or sale status. These remain unknown.

The 月岡 control reproduces 622-2 and 622-1 in AMX. Area differences from
the current outlines are −18.912465005515514 and +10.133526159654139 m²
respectively. Both exceed 1 m². Never substitute these older shapes for
the pinned XML. HON-EDGE-01 remains on registry and prefectural-forest
hold. Its checklist is unsent.

Run `python3 scripts/snowrecon_honshu_amx.py` with stages `towns`, `screen`,
`census`, `buildings`, `grow`, `plan`, `measure`, then `publish` against the
preserved caches. Only `screen`, `census` and `plan` use `--fetch` for missing
terrain or z14 ranges. `verify` checks the external sources, `check` checks
the committed ledger and `queue` prints the ordered XML requests.
No AMX result enters Plot Swipe, the order, Story, Getting there or a
registry packet. A live result requires matching 2026 XML, geometry and
lot-list comparisons, remeasurement and a separate admission decision.

No new site. No AMX screen pass or discretion. The queue is empty.
The 111,449 attempts include 36,515 with DEM gaps, 37,906 relief stops,
1,126 disconnected relief stops, 4,747 low points off base, 1,466 road
stops, 9,461 unverified and 2,183 failed snow checks, 18,028 weak-grid
bounds and 17 full return failures. Of those 17 the strongest median
(06323, assembly 9348) was 125.01638972990543 m, short by 24.983610270094573 m.
Its p25 was 117.04698985602776 m, short by 22.953010143972236 m. No
single-miss exception applies. All 1,759 measured relief misses within 5 m
have a separate exact shortfall even when another gate blocks the site.

The MOJ catalogue returned 503 at 02:04:09 and 02:56:39 UTC on 31 December
2026. No 2026 promotion. Next options are 公図 for the 38 arbitrary-coordinate
windows, the 月岡 action checklist for Edmund, and pending policy decisions.

## Nishiwaga and Tsukioka actions

HON-EDGE-01 is one terrain pass on registry and prefectural-forest hold.
The selected base remains 622-2. The other bases are 652-38 + 652-8,
652-37 + 652-8 and 652-10 + 652-38. All depend on natural ski-through on
622-1. The comparison shows the exact sweep measurements for each assembly.
The selected base is 84.51826718875895 m from E48 in that screen. A road gap
does not establish a legal winter entry. No mapped opening has been confirmed.

The six whole-lot checks found zero mapped ski overlap, OSM buildings or
OSM residential area. Subdivision, resort ownership, assessed value, winter
access and sale status remain unknown. No owner grouping. The downloadable
14-row checklist is unsent. Keep all replies outside the repo. Only status
and ISO date may change. Even twelve clear registry and forest responses
require human review. The packet cannot mark the site verified.

Use `python3 scripts/snowrecon_honshu_nishiwaga.py publish` to replay the
pinned PBF, ski index and MOJ lot cache. Omit `publish` for offline validation
of the committed evidence. The linked action JSON extends the card at load time
without changing the edge geometry, order, Story, access or registry inputs.

Before the AMX screen, the 西和賀町 download guard required 6,501,172 KiB. Available space was
5,742,796 KiB at the decision, 758,376 KiB short after cleanup. The manifest
records each removed Run 94 scratch path and its bytes, both CKAN 503 probes
and the disk readings. No tile requests. All 788 assemblies starting at 11732
were deferred for disk space. The prior per-assembly budget ledger remains the
source for 7,100 union tiles and 6,852 additional tiles. The provisional 572.46 m
span over 80 DEM5A pixels is resolved above. No new site.

## Honshu inventory lot outlines

The 36 numbered HON cards show 1,358 lot records (867 outline and 491 shared-edge neighbours).
Only HON-003, HON-011 and HON-020 reach 99% mapped coverage. HON-033 has
44.05963177133767% numbered coverage and 55.94036822866233% unexplained.
It and all 32 OSM footprints are search areas. Of those footprints 21 have no
mapped lots. These are inventory records only. No new leads, clearing rights
or common ownership are inferred. Registry and prefectural-forest checks remain open.

Pinned MOJ 2026 XML replay covered 34 cards. HON-007 and HON-018 retain the
historical inventory because their local XML archives were unavailable.
The earlier municipal filter clipped the search to buffered outline windows.
Replaying around whole outline lots recovered 23 neighbours entirely outside
those windows. No outline lots or common geometries changed.

| Card | Historical | Current | Outline | Neighbours |
| --- | ---: | ---: | ---: | ---: |
| HON-003 | 45 | 56 | 15 | 41 |
| HON-005 | 16 | 17 | 5 | 12 |
| HON-009 | 7 | 18 | 2 | 16 |

Each addition has a measured area and shared edge in the table. Terrain refers to the
historical group with the longest measured return. Groups over five lots remain
diagnostics. The avalanche screen follows downslope drainage to the return.
Ski features include mapped runs and lifts buffered by 30 m. They alone do not
prove operation or ownership. HON-020's marker is inside the operating Karuizawa
resort. Eight lots have OSM buildings. Assessed value is unknown.

Coverage allocates numbered lots first, then national forest (2025 GIS in 03, 05,
06 and A13 2015 elsewhere), mapped road or water polygons, then unexplained.
Unplaced arbitrary sheets have counts only and zero allocated area. No AMX
fallback was fetched under the disk guard. 西和賀町 retains all 788 deferred
assemblies. Their union needs 6,852 additional tiles out of 7,100, over the 1,500 cap.

Use `python3 scripts/snowrecon_honshu_cardlots.py prepare` with the pinned offline
inputs, `publish` for a cache-only rebuild and `check` for the committed snapshot.
Labels and deferred tile counts live in this product so the deck order, Story,
Getting there, sweep verdicts and registry packet stay unchanged.

## Honshu sweep resume

One site, no new independent site. All 272 qualifying assemblies use the
same ski-through lot, 西川町 大字月岡 622-1. Keep HON-EDGE-01 on registry
hold with 622-2 selected. No verified plots or discretion cases. The top
three bases are 652-38 + 652-8, 652-37 + 652-8 and 652-10 + 652-38.
These are alternatives, never a proposal to buy the whole block. Each
contains the low. Rank up to three lots first, then up to three base lots,
then gentler median base slope, shorter road gap, larger usable base,
greater relief, connected return, median and p25. A road gap is no proof
of entry or winter access. Title, sale, easements, club interests, built-out
subdivision and assessed value remain unknown. No ownership grouping
before registry. No contact. Verify prefectural forest via registry.

The 48 lots have zero mapped overlap with the combined OpenSkiMap areas
(including closed areas), runs, lifts and OSM ski features. GSI's vector
tile lacked a building layer. No building was mapped in the OSM extract.
The selected footprint still uses its own Getting-there and Morioka distances.
On each 3 m grid, steep share and longest D8 run use >35°. The avalanche
screen counts in-site pixels >30° draining by steepest descent to a shortest
shared-edge path between the connected return extremes. It excludes off-site
terrain and does not establish avalanche safety. Avoidance refers to sustained
steep terrain. A modelled cat line establishes no right to clear trees.

The resume processed 75,402 assemblies in saved order. 西川町 and 鶴岡市
finished all 9,356 and 66,046. 西和賀町 retains 788 at zero-based index
11,732. Its next 6,624-tile mosaic exceeds the shared budget. Coverage is
185,012 of 185,800, including provisional results. The Morioka group did
not need a resume and has no positive tier. The single CKAN probe on
2026-12-30 at 15:52:45 UTC returned 503. 山形市 and the 19 unavailable
windows still need archives. Other unlocks include 公図 for the 38 arbitrary
sheet windows, the 月岡 registry checks and pending policy decisions.

In the sweep JSON, crossref lists overlapping cells and zero-based assembly
indices by town for all 158 geodesic 2 km windows. Tested means a lot
intersects the window, even if its low lies outside it. Best is the furthest
stage reached, with town and index breaking ties. Prior stops remain visible.
The upgrade section addresses the original provisional cohort. DEM arrays
hold index, source zoom (15 DEM5A or 14 DEM10B), 5 m relief, 16-grid
median (null when relief already stops it), stop and, if selected, snow cm
and road m at the final provisional grid low. Of 24,582, 833 stopped on
relief and 23,107 on median. The other 642 all lack DEM1A pixels. Rechecks
give code, index, missing pixel count and counts by tile, sorted by snow
margin then road. Snow arrays give index, measured low mesh, G02-22 cm and
verdict. All 6,886 remained marginal (162–182 cm).

Use `python3 scripts/snowrecon_honshu_sweep.py` with stages `resume`,
`upgrade`, `consolidate` for the external checkpoints. Only add `--fetch-gsi`
when acquiring missing GSI inputs. Keep the original sweep pins. Rebuild
the edge and offline order after pinning, then refresh their dependents.
The `publish` stage checks pins and rebuilds offline. Run `check` to audit.

## Northern Tohoku root sweep (before resume)

The sweep recovered HON-EDGE-01 with its stored figures. All 272 terrain
passes share 月岡 622-1. Three combinations need only two lots. Keep
622-2 as the selected base, with 652-8 and 652-10 as alternatives. The
registry packet groups inclusion-minimal base sets by assembly. Of the
272 passes, 230 have a modelled terrain route. None has a sustained steep
warning. There are no discretion cases and no new independent sites.

Of 185,800 distinct assemblies, 109,610 were screened, including 24,582
with incomplete DEM evidence. Resume the 76,190 deferred assemblies in
西和賀町 (788), 西川町 (9,356) and 鶴岡市 (66,046) before calling coverage
complete. Further work depends on the 19 unavailable archives when CKAN
returns, 公図 for the 38 arbitrary-coordinate windows and pending policy
decisions. No policy changed.

This is a terrain screen. Title, ownership grouping, winter access,
easements and sale status are unknown. Check prefectural forest via
registry. No contact. Only base lots enter the packet. Protected neighbours
are for natural ski-through pending a private-land check. No cuts, lifts or
works there. The cat line tests terrain only.

The 31 towns have 2,715 qualifying town-cell intersections. Cells crossing
borders count in each town. 山形市 lacks a local copy of its pinned archive,
so its 30 qualifying cells have unknown prior coverage and remain unsearched.
Elsewhere “searched now” means the lot index was intersected and root
eligibility checked. A cell may have no numbered lots or have deferred roots.
“Before” requires a lot fingerprint in prior Honshu products. Of 40,456
eligible roots, 35,254 stopped at the root plus first-ring relief screen
and 5,202 entered the beam. DEM10B is provisional. A return_bound row has
five connected spans below 135 m (3 m origin and four 5 m grids), proving
the 16-grid p25 cannot reach discretion. The largest of those five is an
upper bound. Provisional DEM rows list required tiles and cannot pass.

The JSON defines positional columns. Lot indices are zero-based positions
in the pinned town lot derivative. Edges give two indices and shared metres,
with 10 m required. Second-ring distances over 300 m are out of scope.
Under-size pairs list index and exact square metres for the root filter.
Links point into each town’s assemblies. Each beam depth records generated
and retained counts. Evidence omits trailing nulls. Look up snow by low
cell and tiles by index in tile_sets. Selection groups shared lots
transitively and prefers fewer lots. Deferred roots retain order and cell
links. The 4,000-tile guard conservatively counts reused tiles too. In
西和賀町 the next mosaic alone spans 6,624 tiles.

Run `python3 scripts/snowrecon_honshu_sweep.py publish` with the pinned
external TOHOKU_SWEEP cache, then `check`. The ledger's sweep command
imports rows separately to preserve the old deck. Upstream stages are
prepare, cells, roots, grow, control, measure and pin for a newly reviewed snapshot.
Only --fetch-gsi enables missing tile requests. Source credit goes to MOJ
2026, MLIT, Forestry Agency, GSI, JMA, OpenSkiMap and © OpenStreetMap
contributors.

## Honshu · Tsukioka decision pack (HON-EDGE-01)

Terrain pass · registry hold. The two lots have a connected return of 165.6226249382113 m.
The 622-2 base spans at most 178.47151202795092 m against a 300 m T-bar minimum.
622-1 is travel-only. No clearing or construction is assumed. The ground supports a
1.2418813844421341 km climb entirely inside the two lots, but neither endpoint is
mapped open. Ministry vegetation polygons (map creation year 2000, survey date
unknown) and the annotated GSI aerial cannot establish winter tree spacing.
The 981 m return trace on 622-1 is a path through the measured patch, not a surveyed trail.

The road 84.51826718875066 m away is E48, with no confirmed entry. Winter access,
sale, easements, grouping and ski-through rights remain unknown. Check prefectural forest
via registry. One unsent inquiry covers both lots. No contact was made.

Excluding protection forest leaves 215865.01544284326 m² of 622-1. The diagnostic
combined footprint after the national cut returns 132.83108877897473 m, short by
17.16891122102527 m. Never admit this as a base without a new decision and legal review.

The card joins the decision pack by footprint key. The shared Story inventory and
Getting there distances are unchanged. See `scripts/snowrecon_tsukioka_sources.json`
for the search log, including failed requests. Rebuild offline with the pinned
Honshu Gassan and rule-refresh caches and the named snapshots in `TSUKIOKA_CACHE`
(default `~/.cache/snowrecon/tsukioka`). Run `python3 scripts/snowrecon_tsukioka.py --roads`
to derive roads.json from the pinned Tohoku extract, then `python3 scripts/snowrecon_tsukioka.py`.
Check with `python3 -m pytest tests/test_snowrecon_tsukioka.py` and
`node tests/honshu_edge_browser.cjs`.
## Honshu · closed-resort follow-up

Close the **tested** closed-resort roots as a source of five-lot leads. Of 44 attempts
from 13 windows, 40 stopped on relief, two on base size and two on a protected low.
The best measured span was 28.950000000000017 m on three lots. No pass or discretion.
This is a bounded search around low points using the previous neighbour tables and
beam, not a claim about every five-lot combination on each mountain.

All 28 incomplete attempts now have a complete surface. Four used GSI DEM5A.
For 24, both DEM5A and DEM1A were incomplete, so DEM10B is provisional.
The best recovered span was 16.460000000000036 m. The relief guard stops
below 145 m, before any return, snow or access claim.

The archive hold remains provisional. After three spaced catalogue passes,
27 lookups were unavailable. Two known resource links redirected to a notice.
Of 84 windows, 55 of 65 checked lacked a numbered low (84.62%). If all 19
unchecked windows have one, the gap falls to 55/84 (65.48%). Reopen those
19 on receipt of pinned archives and recalculate the 70% stop before growing lots.

OpenSkiMap runs and lifts extend the earlier resort screen, retaining the 30 m
line corridor and >10% per-lot overlap rule. Among 764 previously incomplete
alternatives, 133 have mapped resort land, 601 clear this map screen and 30
remain unresolved. A mapped hit can exclude a site even with missing lots.
No mapped clearance establishes title. No grouping before registry lookup.
All other holds, including prefectural forest, remain in force.

See `docs/snowrecon_honshu_retry.json` for per-lot overlaps, tile gaps, exact
shortfalls and request history. The offline builder is
`python3 scripts/snowrecon_honshu_retry.py`. To repeat the outage study use
a fresh external `HONSHU_RETRY` directory, run
`python3 scripts/snowrecon_honshu_retry_archives.py` three times at least ten
minutes apart, then run the builder with `--scan` using the pinned #398 and #407
caches. A new archive or viable relief requires a new analysis before publication.
Review the evidence before updating its privacy digest.


## Honshu rule refresh · 30 December 2026

**HON-EDGE-01, 西川町 大字月岡, passes the terrain screen and stays on registry hold.**
The two lots form one site. Only 622-2 is a base. A12 06 and A13 08/10 each cover
0 m² there. On 622-1, 18,573.670682340846 m² is protection forest. Keep it
natural ski-through only, subject to rights. Both lots have zero mapped resort
overlap and no land-use stop. The 2025 national overlap on 622-1 is
83.80670527484541 m², at most 2.1149620322425555 m deep. The ≤5 m allowance
applies only to public boundaries. Protection forest remains excluded from bases.

After removing that overlap the DEM1A low remains on 622-2. Relief is
281.250395591783 m, return 165.6226249382113 m, median 151.20971710564777 m
and p25 145.4875212716246 m. Steep run 48 m, maximum 64 m. Both snow tests
pass at 269 cm (G02-12) and 251 cm (G02-22). Nearest road is 84.51826718875066 m.
Registry, common ownership, prefectural forest, canopy, winter access, easements,
sale, cat route and lift feasibility remain open. No title or operating rights inferred.
Consult [the unsent packet](snowrecon_honshu_rules_packet.csv) base first.

The [replay](snowrecon_honshu_rules.json) keeps old stops by source row and index.
Over-cap alternatives stay out. Missing footprints cannot establish resort clearance.
The five alternative bases share 622-1 and are not separate leads. Check the
[earlier survey](snowrecon_honshu_closed.json) for all original low points.
The new per-window review supersedes its global stop. Seven numbered lows and
six road-strip alternatives received whole-lot neighbour checks. Of 44 attempts,
28 lack full DEM5A coverage, 12 miss relief, two roots are too small and two
are protected. No new closed-resort lead. District-only numbers for the 38
arbitrary-coordinate windows are survey requests, never parcel matches.
The 19 missing windows remain untested. Network retries are pending.

Run python3 scripts/snowrecon_honshu_rules.py --scan with the pinned external
caches to refresh measurements. Rebuild honshu_edge, honshu_order --offline,
honshu_closed publish, honshu_rules and story in that order using the
snowrecon_ scripts. Check the reviewed digests after inspecting the changes.

## Honshu closed resorts · 30 December 2026

**Provisional survey hold.** Of 84 windows reaching parcel checks, 65 had the low point's municipal
archive. 55/65 (84.62%) checked lows had no numbered public-coordinate lot.
The other 19 windows are untested. If all have lots, the gap rate is 55/84 (65.48%),
below 70%. If none do, it is 74/84 (88.10%). Retry those 19 windows before
treating the hold as final. The checked sample alone triggered the provisional stop. Stop before growth,
routing and return tests. No assemblies, new cards, passes or discretion decisions.
Keep the registry on hold and prefectural forest and snow unverified. Use
[survey requests](snowrecon_honshu_closed_packet.csv) for 地積測量図 / 公図.
Districts locate requests only. Never infer a 地番, move the low or align arbitrary sheets.

The [screen](snowrecon_honshu_closed.json) combines 126 abandoned OpenSkiMap areas,
36 HON leads and zero in-region Wikidata P576 points. Four merges leave 158 windows.
70 stopped on snow, one lacked snow, one lacked DEM and two were wholly national
forest. Northern Tohoku lost 21 of 37 to snow. Morioka Highland reached only 60 cm
but 国設八幡平 reached 285 cm. Window maxima and observed DEM5A extrema are
screening evidence only. See valid pixel counts for holes.

29 of 56 municipalities had usable pinned archives. 25 catalogue requests returned
503 and two downloads were not archives. Of 166,806 parcel-window intersections,
139,832 were under 1,000 m². Only ten numbered lots covered a measured low, three
under size. None duplicated a ledger fingerprint. The 55 gaps include six road-strip
alternatives within 50 m, 38 arbitrary-coordinate district matches, ten public coverage
gaps and one unresolved. See the exact offsets and losses before any resurvey.

[The operator](https://web.archive.org/web/20221026041254/https://www.echovalley.co.jp/news/175/)
reported HON-013 suspended in October 2022. Reopening is unconfirmed.
[Kawasaki's council minutes, pp. 16–19](https://www.town.kawasaki.miyagi.jp/uploaded/attachment/9619.pdf)
confirm HON-018 closed after 2023–24. Both stay class 3 on forest alone.
Operating polygons in the screen describe map labels only.

With the pinned external cache run `python3 scripts/snowrecon_honshu_closed.py scan`,
then repeat with `publish` and `check`. Only `fetch` requests fresh source inputs
and proposes new pins. Review availability and hashes before changing the manifest.
After retrying the failed archives, recompute the gap rate. At 70% or below,
resume with whole-lot adjacency
and at most five lots. Group by common ownership only after registry confirmation.

## Honshu boundary review · 29 December 2026

[Open HON-EDGE-01 in Plot Swipe](index.html?plot=HON-EDGE-01#snowrecon-honshu) · [Measurements and ledger audit](snowrecon_honshu_edge.json)

西川町 大字月岡 622-2 + 622-1 is an unranked **national forest boundary-review exception** (`boundary_review`). It fails `national_10m_through` because the mapped overlap is about 84 m² and up to 2.11 m deep. After exclusion all vertical cutoffs pass (relief 281.25 m, connected return 165.62 m, median 151.21 m, lower quartile 145.49 m). It has no vertical shortfall and stays outside discretion ranks. Confirm the mapped boundary, exclude the overlap and check title and prefectural forest status before relying on the two lots. Most of the area is on the protected ski-through lot. No clearing there. GSI aerial imagery shows extensive canopy and cannot establish a usable natural return. The five alternative bases share that terrain and appear on the same card. The original Gassan report and ledger keep their existing verdicts.

The audit checked 522 ledger rows and 826 alternatives. Of 149 with mapped national forest overlap, three exceeded the 5 m depth screen. All 146 remaining entries also failed another gate, so there were no additional geometries eligible for subtraction. First stops were low outside base (85), return (54), DEM unavailable (5) and relief (2). Two records lack 2025 forest evidence and stay unresolved.

Rebuild with `python scripts/snowrecon_honshu_edge.py`. The [source file](../scripts/snowrecon_honshu_edge_sources.json) contains the sole 622-2 geometry extracted by 所在 and 地番 from the pinned MOJ 06322 lot cache. The ledger supplies 622-1. Aerial hashes use paths relative to [GSI seamlessphoto](https://cyberjapandata.gsi.go.jp/xyz/seamlessphoto/). The map shows cadastral outlines. The exclusion and setback tests use the Gassan report’s DEM1A measurements.

## Honshu v6 municipal disposal search

No confirmed offer or registry request. Across 39 target municipalities the 2015–2026 search reached 34 sites. Four robots files were inaccessible and one host failed TLS. The source manifest pins discovery samples, 18 prospectus PDFs (one too sparse for text screening), the Nagano 飯綱高原 market sounding and the inventory sources. KSI's static page supplied no listings and its filtered searches and API were off limits. Company and historical coverage remains incomplete. A sounding or an asset entry cannot establish availability.

Nine municipal land registers yielded 4,430 selected ski or forest entries. The edition is R6 except for 湯沢町 H28. The source-specific filters are in `snowrecon_honshu_disposals.py`. The 20201 and 06201 archives were unavailable. Require unique full labels and hold mapped area discrepancies over the greater of 1 m² and 5%. The 355 public matches form 160 shared-edge groups of like use and land status. No adjoining private protected runout was documented. Of 152 measured groups none qualifies. 高山市 朝日町万石 has 37,168 m² across seven former-ski lots and only provisional DEM5A. All five snow checks fail and the connected return is under 41 m. The CSV lists only former-ski inventory matches. Do not order titles.

Run `python3 scripts/snowrecon_honshu_disposals.py` with `harvest`, `match`, `measure`, then `publish` from the repo root. Harvest checks the manually screened manifest offline unless given `--online` for missing pins. Keep DISPOSAL_CACHE outside Git. Reuse KOKUYU_CACHE with snowbelt inputs in p1 and SNOWRECON_DEM_CACHE. Extraction uses PyMuPDF, openpyxl and xlrd, online harvest uses Protego, and lift context uses osmium. Row references are spreadsheet rows, PDF text lines or Hida page × 1000 plus title y. Review every changed field before refreshing the three privacy hashes. No source text or contacts belong in Git.

## Honshu v6 · 西川町 月岡 and the deep-snow search

[Measurements and first stops](snowrecon_honshu_gassan.json) · [Registry packet](snowrecon_honshu_gassan_packet.csv) · [Source hashes](../scripts/snowrecon_honshu_gassan_sources.json)

**No pass or discretion.** The registry packet has only its header. P1, P2 and the snow floor remain pending acceptance. The registry stays on hold. Private forest planning coverage does not establish title. Coordinates are longitude then latitude. Parcel areas use UTM 54N and the 2025 forest overlay uses EPSG 6678. The depth interval describes numerical convergence on indicative maps, with no implication of survey precision.

- 西川町 大字月岡 675-1 alone misses relief and return. In the pair, protected 622-1 carries the low and overlaps mapped national forest by 83.80670527484541 m². The 3 m DEM1A grid has no four-neighbour route back to 675-1 within 25° that avoids national forest. The runout remains a policy diagnostic. Allowing it alone would not solve the overlap.
- Of 87 other numbered lots intersecting the 300 m search, 13 reached measurement. Six place the low on an added unprotected lot but disconnect the base from 675-1. Replacing 675-1 entirely gives six alternatives, each still using 622-1. Removing just the overlap retains the return but leaves zero clearance. Removing a 10.01 m buffer to enforce at least 10 m drops all six median returns below 102 m. Park 月岡 pending a boundary determination or a change in the treatment of protected ski-through terrain. No subtraction changes a legal lot.
- Replayed 56 西川町 attempts from three earlier seeds, covering 54 distinct assemblies. All had land-use coverage. Relief stopped 46 and median return stopped 10.
- Across 西川町, 大蔵村, 鶴岡市 and 由利本荘市, 1,044 road-screened town and mesh combinations at G02-22 ≥236.4 cm yielded 20 corridors. Twelve lacked a numbered lot at the low, two lacked a connected cover, three hit national forest, one farmland and one a protected base. The remaining 大字入間 cover used provisional DEM5A and missed median return by 5.17903072828398 m. The beam keeps 12 paths per depth up to ten lots including 0.1 ha connectors. It does not exhaust every possible assembly.

Run `python scripts/snowrecon_honshu_gassan.py` with the pinned private cache under `GASSAN_CACHE` (default `.scan/gassan`). Add `--scan` to regenerate the stages. The manifest lists cache paths for the MOJ outlines, MLIT layers, OSM roads and ski ways, GSI tiles, forest indices and saved measurements. Use the frozen #188 ledger at `62b899719dc9f0128b960e6821d5a1996fba2b33` as `ledger.json` and its r1 measured cache as `r1.json`. This separate report leaves that ledger unchanged. See the report for Forestry Agency attribution and all unrounded results.

## SnowRecon Run 90 · Pause lookup on eight sites and review the current-normal search

[Hand-off note](snowrecon_handoff_note.md) · [Decision maps](index.html#snowrecon-decisions) · [Trial records](snowrecon_g02_22_search.json)

G02-12 remains live. The five G02-12 baseline plots keep their ranks and membership. All five are labelled **unverified (snow hold)** in the deck and batch CSV because none passes G02-22. The batch, preview and conditional exports add four columns for current depth, verdict, hold and the note link. Pause lookup for HB-001, 004, 005, 007, 008, 021, 025 and 031. Run 89's comparison covers the earlier 13 sites. Its counts exclude the new search.

[HB-035](index.html?plot=HB-035#snowrecon-decisions) is one complete MOJ 2026 lot at 占冠村 字トマム 1827. It requires G02-22 plus Kamikawa v2. Its natural return passes, and a straight lift fits. Capacity is the operational concern. The four Run 87 envelopes retained just the original lot within the access and terrain constraints. The GSI terrain rays to Furano and Yōtei are blocked. The card and one conditional CSV entry are separate from the historical scenario totals, verified rankings and live shard.

The read-only objective uses the existing return, lift and regional switches plus G02-22. Only Kamikawa may use v2. Every group has its own 120 evaluations and 1,500 DEM1A tiles. The three groups run independently and publish in priority order. Within a group the closest of the three OSM base lifts comes first, followed by descending coarse relief. Whole lots can extend past the one-cell halo. A window's snow pass never substitutes for the measured base. A limit is unresolved. Listed towns require registry review. The two Run 76 Akaigawa controls are separate from new searches. Base 3 now passes snow but includes protected ski-through, outside this objective. Base 4 fails return.

**Discretion review (28 December 2026)** — The decision deck lists exactly one shortfall of up to `discretion_margin_m` from `scripts/snowrecon_us_gates.json` only when every other gate passes. It never grants a verified pass. Compare the source decimals before formatting. No eligible Run 90 or existing HB result was found. The held measurements are visible in Decisions. HB-014 misses both median and p25. HB-019 overlaps an operating resort. HB-020 lacks registry clearance.

For a source cross-check I recovered the reserved HB-019 and HB-020 identities from Run 63, matched their lot fingerprints to the ID book, reopened the pinned MOJ XML and ran the parcel audit and DEM1A MSR. Both audits returned ok. HB-020 has 149.69137498067772 m median (0.30862501932228 m under 150 m) and 148.62277874474643 m p25. Its legacy 5 m grid measures 149.64474482681385 m (0.35525517318615 m under 150 m). HB-019 has 152.25184112365437 m median and 151.95814867103456 m p25, but the legacy 10 m return is 148.6341093283698 m (1.3658906716302 m under 150 m). A passing search mesh is insufficient to certify a base. Retired IDs, screen-only misses, component corridors, budget stops and incomplete evidence cannot be promoted.

Of 2,744 passing grid cells, 723 were previously skipped for snow. Another 470 were listed or unfinished. The three groups opened 1,036 cells for whole-lot search. There were 280 new search evaluations and two controls. These are terrain evaluations, not unique sites.

| Group | Cells opened | DEM1A evaluations | Full coverage | DEM1A tiles | Trials left at limit |
|---|---:|---:|---:|---:|---:|
| Furano | 262 | 42 | 28 | 1,309 | 0 |
| Niseko/Rusutsu | 484 | 120 | 112 | 429 | 200 |
| Otaru/Sapporo | 290 | 120 | 120 | 83 | 90 |

Many trims shared a base cell. In 喜茂別町, 98 measurements were marginal at 153 cm. In 札幌市, 116 failed at 151 cm. No Otaru assembly reached DEM1A before the group cap. Resume the limited trials before drawing a wider conclusion.

Reproduce with the pinned MOJ, MLIT, GSI, OSM and Run 87 model caches. The snow resume is a read-only diagnostic, repeated by the main search. Run the model step with the Run 80 environment variables `MODEL`, `RANK_PYTHON` and `SNOWRECON_RANK_PYTHONPATH`. The ID book contains the reserved identity. For future new sites use `python3 scripts/snowrecon_current_cards.py --reserve` and refresh affected input stamps before publishing.

```sh
python3 scripts/snowrecon_opportunity.py --resume snow --source G02-22 --municipalities 美瑛町,上富良野町,富良野市,中富良野町,占冠村,南富良野町,倶知安町,京極町,喜茂別町,赤井川村,仁木町,余市町,留寿都村,小樽市,札幌市,古平町
python3 scripts/snowrecon_g02_22_search.py --groups furano,niseko-rusutsu,otaru-sapporo
python3 scripts/snowrecon_current_cards.py
python3 scripts/snowrecon_decision_deck.py
python3 scripts/check_snowrecon_polygons.py
```

## Honshu ledger r2 and northern corridors

[Ledger r2](snowrecon_honshu_ledger.json) keeps 522 disjoint selections and 826 alternatives. Each alternative points to its conflicting selections in `overlap`. The 408 omitted pairs now have fingerprinted first stops in `uncapped`. Of these, 336 stopped before terrain and 72 entered the ledger. The original 2,537 DEM1A tile reservations and 576 additional reservations are reported separately. P1, P2, snow-floor policy and registry decisions remain pending acceptance.

Connected return must reach 150 m independently, including on imports where the source G6 describes grid statistics. The three discretion cutoffs are relief 150 m, 16-grid median return 150 m and lower quartile 140 m. One shortfall up to 5 m on the original value can earn discretion. The top-level tier governs selection. The older nested review describes single-grid misses only. Unverified snow stays unverified and cannot receive a paid rank. HON-003 stays out because its relief is 147 m and connected return is 78 m. 古屋敷 misses both return tests. 平川 1-6 fails G02-22 snow at 151 cm.

The [northern funnel](snowrecon_honshu_corridors_b.json) covers eight towns in the published order. Of 1,709 eligible mesh cells, the engine found 72 corridors with at least 145 m of vertical. Eighteen had connected lot cover. All stopped before final terrain testing. 岩泉 had no qualifying cells. The two packets contain headers only.

For replay, start from the #169 external packet and growth caches described below. Use the engine and snowbelt modules at the commit in `scripts/snowrecon_honshu_corridors_b_sources.json` on `PYTHONPATH`. Stage that commit’s snowbelt and corridor A JSON as `snowbelt.json` and `a.json` under `SNOWRECON_LEDGER_CACHE`. Stage the pinned archives, numbered lot extracts named by code with a `.lots` suffix, and mosaic tiles in `SNOWBELT_CACHE`. Use a separate `CORRIDOR_CACHE` for engine intermediates. Keep the pinned terrain tiles in `SNOWRECON_DEM_CACHE`. Run the ledger CLI stages `uncap`, `corridors`, `r2`, then `publish` from the repository root. The last step rechecks the four cached input hashes and writes only the ledger, northern corridors and their packets.

The corridors stage checks the imported module files. When the engine changes, use an isolated checkout at the pinned commit to reproduce r2. To upgrade, review the new engine and snowbelt code together, update engine_commit and both module SHA-256 values, regenerate the upstream inputs and northern caches in fresh directories, compare measurements and selected keys, then update cache pins and the reviewed privacy digest. Publish twice and compare bytes before accepting the new pins.

## Honshu northern extension and Iwate P2

[P2 town evidence](snowrecon_iwate_p2.json) is **pending acceptance**. The 森林資源管理図 join uses 林班 and 小班 within each municipality. Multiple rows contribute adverse flags together. Public or sharing-contract land within 30 m prevents clearance. School or ambiguous classifications stay on hold. Town gates are 99% polygon joins, 98% of municipal A13 layer 09 covered, and 19 of the 20 smallest normalized geometry hashes agreeing on protection with layer 10. Only 岩泉町 meets all three. Lot clearance also requires 95% polygon coverage and more than 30 m from layers 08 and 10. Incomplete towns keep their adverse flags and use the 08/09/10 P1 fallback. All registry statuses remain on hold.

Stage the pinned Iwate CSVs and ZIPs from both Iwate manifests and the additional MOJ ZIPs in the external MOJ cache. Run the sequence below with a fresh ledger cache. The northern extension uses r1's first 80 road-ranked pairs per town, then tests growth to six lots. Supplemental G02 files are pinned separately. The four snow verdicts use the measured low point when available. G7 records the G02-22 v2 verdict. Missing or marginal snow remains unverified. 平川市 小国和古婦沢 1-6 fell from 210 cm to 151 cm, below the G02-22 v2 failure cutoff. Morioka distances use the shortest directed public-road path between road nodes nearest station node 3647437876 and the low point. Snap distances are separate. The 80 km ring does not estimate winter travel time.

The [packet](snowrecon_honshu_registry_packet.csv) separates paid ranks from blank-rank yes/no inquiries for 岩手県森林整備課. Both require registry-stage or eligible discretion rows with passing G02-22 v2 snow. The packet is currently header-only. The broader near band is for growth trials only. No inquiry was sent. Never publish register text or replies.

## Honshu ledger r1

The [ledger](snowrecon_honshu_ledger.json) combines resort groups and the full parcel pool. Selected rows share no lots within a lane. Overlapping alternatives retain their fingerprint and measurements. Strict bases exclude A13 layers 08 and 10 and A12 layer 06. The ski-through lane allows adjacent protection forest without clearing and keeps the low point on the base. Neither lane proves private title. P1 means every base parcel is over 30 m outside A13 layer 09.

Use B's extracted MOJ and road cache (`SNOWRECON_MOJ_CACHE`), the pinned Honshu and water archives (`SNOWRECON_HONSHU_BATCH_CACHE`, `SNOWRECON_LANDUSE_CACHE`) and an external `SNOWRECON_LEDGER_CACHE` with A's cache under `resorts/` and a dedicated `dem/`. Start a new cache if inputs change.

```sh
export SNOWRECON_DEM_CACHE="$SNOWRECON_LEDGER_CACHE/dem"
for step in ingest measure grow packet; do
  python3 scripts/snowrecon_honshu_ledger.py "$step" --towns || exit 1
done
```

Growth allows 0.1 ha connectors, six lots and 200 attempts per seed within a 3,000-tile DEM1A budget. G0–G8 cover numbered lots, overlays, base low point, DEM, relief, steep runs, connected return, diagnostic v2 snow and road access. DEM5A stays provisional. Cache-only `publish` stamps the [lookup CSV](snowrecon_honshu_registry_packet.csv) into the JSON. Store only registry status. No HB allocation.

**Paid registry lookup on hold pending the snow-normals decision.** At the measured low point of 平川市 小国和古婦沢 1-6, G02-12 reports 210 cm and passes diagnostic v2 only. The G02-22 replay in #169 reports 151 cm, below both Tohoku floors (v1 236.4 cm and v2 172 cm). This affects the strict base and its ski-through configuration with 1-3. Neither is in the paid packet. Choosing v2 alone would leave both below the newer floor.

## SnowRecon Run 88 · Search under the three pending decisions

Open [Policy decisions](index.html?search=88#snowrecon-hokkaido-batch) to compare the recorded replay with the bounded search. The [search evidence](snowrecon_preview_search.json) records each attempt by outline hash. Counts include the live five. A slot is a terrain evaluation, and several trials can use the same tiles or share a lot. A limit is unresolved, including when the cat-route window would exceed the tile cap.

Run `python3 scripts/snowrecon_preview_search.py` with the standard pinned source caches. The BST, components and pipeline CLIs also route `--objective preview` to that one coordinated search so the stages share a budget. The live workflow remains the default. The preview requires the current baseline. It uses a read-only objective with grading, optional T-bar and Kamikawa v2. The search covers all three areas together. Only natural-return road misses get a second attempt with a relocated station. Graded-only road misses stop at the original access check. A budget hold remains eligible for retry even after DEM1A measurement. Ski-through stays off. Whole-lot downhill prefixes continue beyond the first eligible prefix. DEM1A checks both grading grids on each sufficiently high trim with usable coverage. A feasible cat route is mandatory.

All 126 Run 76 Kamikawa cells are inside the 172-cell Furano search. 占冠村 had no qualifying open or parcel-screen cells. Of 1,464 marginal cells, 270 would pass using the lower calibration bound of 73 cm plus the same standard error. The report lists those meshes only for sensitivity analysis. It never uses them for site admission.

**No distinct additions.** Eight Otaru attempts shared existing lots, including the first expansion beyond trial 27 in each of the three Run 82 corridors. Of 376 attempts, 63 reached DEM1A and 314 hit a limit. One of the 63 lacked tile budget for the cat-route window. The search used 1,497 of 1,500 tiles. Continue the 314 deferred attempts before drawing conclusions about the rest of the belt, particularly Date, Sobetsu and Akaigawa. All three switches together still give 13 including five live sites.

## Honshu snowbelt · P1 (pending acceptance)

The [28-town scan](snowrecon_honshu_snowbelt.json) found **no new lead**. Of 1,669,205 whole numbered lots, 987,483 met the P1 screen before area and farm filters. The 340 strict and 18 ski-through assemblies stopped first on relief (270), incomplete terrain (77), land use (7) or a low point off the base (4). No assembly reached the 16-grid test. The [registry packet](snowrecon_honshu_snowbelt_packet.csv) has only its header.

The 5 m discretion rule added **zero cards**. A single relief or connected-return miss of at most 5 m can receive tier `discretion` only if all other gates and the 16-grid test pass. The original failed gate stays false. The scan uses unrounded pixel spans and records the measurement and shortfall on any qualifying card. Missing or marginal snow evidence cannot qualify. P1 remains pending acceptance.

The closest relief miss was 99.4881390472839 m in 鶴岡市, short by 50.5118609527161 m. A different 鶴岡市 assembly had the longest connected return at 52.53708643681273 m, short by 97.46291356318727 m. It had 262.6325228792806 m of relief, unknown land use and a low point off the base. Both used provisional DEM5A. The strongest DEM1A result, in 魚沼市, had 70.80818741596161 m of relief and 42.332824275593396 m of connected return.

P1 (pending acceptance) means a whole single-polygon base lot inside its N03 municipality lies over 30 m outside A13 layers 08, 09 and 10. No private title or permission is inferred. All roles exclude A12 layer 06 overlap. The ski-through lane allows an upper lot intersecting both 09 and 10 outside the national buffer, subject to registry review and no clearing. The search ranks lots touching 300 m windows around abandoned or disused [OpenStreetMap](https://www.openstreetmap.org/copyright) ways first, then by area. It grows up to six lots with at least 10 m of shared edge. The 0.1 ha minimum permits small connectors. Outside those windows, strict groups must total at least 2 ha. This greedy search does not enumerate every combination. Base lots are disjoint within each lane.

DEM1A was incomplete on 136/358 assemblies (38.0%), including 63 with no coverage. The 40% backup trigger was not reached. There were 222 complete DEM1A results, 56 provisional DEM5A results and 80 with neither surface, three of which stopped earlier on land use. Missing lows have null snow fields. G7 records diagnostic Tohoku G02-12 v2. Both Tohoku versions on both editions remain visible for all towns. No snow policy changes. For 15/16/20/21 only, the regional diagnostic uses 80 major resort bases and G02-22, giving 158.5 cm with SE 11.45 cm. Of 41 full JMA normals, 40 had a mesh value. Median station minus mesh was +7 cm with MAD 2 cm. The four prefecture summaries are in `calibration.by_pref`.

Rebuild from the repo root using a new private cache and the [source pins](../scripts/snowrecon_honshu_snowbelt_sources.json). Keep the raw inputs outside Git. `sources` checks SHA-256 on replay. A missing or changed MOJ archive excludes that town. Empty GSI files record 404 responses. `publish` uses only cached inputs. The separate `sources --pin` command records new GSI tiles during acquisition.

```sh
export SNOWBELT_CACHE="$(mktemp -d)"
for step in sources calibrate seeds; do
  python3 scripts/snowrecon_honshu_snowbelt.py "$step" || exit 1
done
for pref in 06 15 16 20 21; do
  python3 scripts/snowrecon_honshu_snowbelt.py scan "$pref" || exit 1
done
python3 scripts/snowrecon_honshu_snowbelt.py publish
```

The [r1 ledger](https://github.com/Horizon88/land-app/blob/eb640f890c123e4c79d675124b9855d85c36b606/docs/snowrecon_honshu_ledger.json) shares 56 individual lots and zero assembly fingerprints. Deduplicate by municipality, 所在 and 地番 when combining the rows.

* 15226 南魚沼市 樺野沢 — 91-1, 102, 110-2, 111-5, 112-1, 112-2
* 15226 南魚沼市 石打 — 921-3, 1241-3, 1242-3, 1243-2, 1257-2, 1266-3
* 15461 湯沢町 大字三俣 — 719-1, 719-2, 722-4, 723-12, 724-1, 726-2, 728, 740, 741, 743-3, 743-7, 756, 870, 872, 883-4, 885-1, 886, 897, 1354, 1359-1
* 15461 湯沢町 大字土樽 — 731-71, 731-149, 731-153, 731-173, 731-174, 731-177, 1883-1, 1883-6, 1918-1, 1929-3, 2041-13, 6732-6, 6732-7, 6732-8, 6732-9, 6732-11, 6732-12, 6732-13, 6732-14, 6732-15, 6732-16, 6732-17, 6732-20, 6732-21

## Honshu terrain-first corridors · Plan A (pending acceptance)

The [28-town screen](snowrecon_honshu_corridors_a.json) produced **zero new leads**. Of 6,206 town–mesh cells (boundary cells can repeat), 443 connected slopes met the 145 m floor, including 78 in 2 km resort windows. The low point fell outside numbered lot coverage in 392 cases. Of the remaining 51, nine lacked an eligible base geometry or area, nine lacked a numbered upper lot and 26 lacked a connected cover within eight lots. Seven covers failed whole-lot checks, three on national forest, three on farmland and one on a protected base. No assembly reached DEM1A or 16-grid testing. Every corridor has a first stop. Neither backup triggered. No lot set matched the snowbelt replay and the [registry packet](snowrecon_honshu_corridors_a_packet.csv) has only a header.

Screen edge-connected 15–25° DEM5A pixels outside national forest within 1 km of roads. Use G02-22 v2 minus one standard error for Tohoku in 06 and the diagnostic Hokuriku-Shinetsu fit in 15/16/20/21. DEM10B filled gaps on 134 corridors during screening only. Sustained steep runs in bounding boxes are context. The lot search follows one path per reached lot from the original low, allowing 0.1 ha connectors and requiring a covered 145 m climb. It can miss alternate paths and omit side branches. Protected private-plan lots can only be ski-through above the base. Ownership remains on registry hold. P1, P2 and snow floors remain pending acceptance.

V4 counts relief (150 m), median return (150 m) and lower-quartile return (140 m) separately. Exactly one unrounded miss of at most 5 m qualifies for discretion if other gates hold. The lower snow bound is for discovery only. A positive tier requires the upper bound, a passing v2 verdict, confirmed capacity, strict DEM1A evidence, P1, P2 and registry clearance. Unknown evidence keeps an otherwise eligible row unverified. HON-003 stays out because 147 m relief misses by 3 m and 72 m return misses by 78 m.

Reuse the private snowbelt cache above and [additional GSI pins](../scripts/snowrecon_honshu_corridors_sources.json). Add `--rebuild` to regenerate intermediate screens and covers, and `--acquire` only for initial GSI retrieval. Repeat without either option for cache-only publication.

```sh
python3 scripts/snowrecon_honshu_corridors.py --prefs 06,15,16,20,21 --out docs/snowrecon_honshu_corridors_a.json
```

For other regions set distinct `SNOWBELT_CACHE` and `CORRIDOR_CACHE` directories. Supply `--base-sources` with a flat snowbelt-format inventory of local archive filenames and hashes, separate `--sources` for mosaic pins, `--prefs` and a separate `--out`. The ledger supplies P2.

## Honshu parcel gaps · Plan A v5 (pending acceptance)

The [gap register](snowrecon_honshu_mojgaps.json) contains 408 unique lows from 515 corridors. **No new lead** entered the [packet](snowrecon_honshu_mojgaps_packet.csv). Every land registry decision stays on hold. P1, P2 and the snow floors remain pending acceptance.

| Class | Lows | Evidence |
| --- | ---: | --- |
| a | 9 | A public 道/水 strip contains the low and a numbered corridor pixel lies within 50 m. Under 10% triggered the shift backup. No low moved. |
| b | 334 | The e-Stat district matches a 大字 with 任意座標 sheets. A name match only identifies a search area. |
| c | 62 | No numbered corridor pixel within 50 m. A public sheet envelope covers 35 lows. The other 27 have a public 大字 match only, all in 山ノ内町. The field `public_envelope` distinguishes them. |
| d | 3 | No matching sheet found. These are two 十日町市 lows (中村, 江道) and one 南魚沼市 low (荒山外). Plan B can join `gaps` on `code` and `low` for the national forest check. The absence of a match cannot establish title. |

The blind placement test selected 200 public XML sheets per prefecture by ascending SHA-256, including two extra calibration towns from the pinned P2 archives. It removed absolute locations, then fitted centred road and water strip midpoints to OSM roads and GSI optimal vector lines near the district representative point. Similarity registration used nearest neighbours, with affine fallback. Only 278 of 1,600 sheets produced fits. The median and p90 in `holdout` describe fitted sheets only. All eight prefectures missed both 5 m and 15 m limits. No arbitrary sheet was placed. The `requests` dictionary groups numeric 地番 by municipality code and 所在 for 地積測量図 / 公図 lookup. It is a district inventory, not evidence that a specific lot covers the low.

An eight-path beam preserved all 25 earlier covers. It found 71 covers on 38 corridors (70 unique lot fingerprints). First stops were 45 national forest, 12 farmland, 12 protected base, one municipality and one incomplete DEM. The six-lot 赤土 cover in 魚沼市 had DEM1A coverage of 0.9994969808585819 and no complete DEM5A backup. The search can still miss paths. Each resort uses the lowest mapped lift endpoint and requires the corresponding line within 10 m of the assembly. Two sites lacked lift lines, 28 lacked a numbered station lot and seven had no connected lift cover. HON-011 stopped on protected base, HON-020 on the municipal boundary and HON-003 on farmland. Existing site-level T-bar results are context only. HON-003 also misses both 150 m cutoffs with 147 m relief and 72 m return.

### Reproduction

Use the previous corridor and snowbelt caches in `CORRIDOR_CACHE` and `SNOWBELT_CACHE`. Set `NORTH_CACHE` to the #179 replay directory containing `source` and `committed-work`, and `P2_CACHE` to the pinned #169 archives. In a private `GAP_CACHE` stage #179's northern corridor JSON, its sources and the Iwate P2 sources as `b.json`, `bpins.json` and `p2.json` from the exact commit in the [inventory](../scripts/snowrecon_honshu_mojgaps_sources.json). Retain the original e-Stat ZIP bytes because repackaging can change hashes. The georef step uses Python mapbox-vector-tile. Use `--acquire` on preparation steps only for missing e-Stat and GSI sources.

```sh
for stage in diagnose shift georef resorts publish publish; do
  python3 scripts/snowrecon_honshu_mojgaps.py "$stage" || exit 1
done
```

The corridor engine also accepts `--seeds` with an array of code, original low and new_low coordinates and a distinct `--out`. It checks the lowest numbered pixel and the 50 m horizontal and 5 m vertical bounds. The original corridor product retains its measurements. The gap publication reapplies current eligibility checks to cached measurements and omits unverified rows from the packet.

## SnowRecon Run 87 · Storm capacity and the operating model

Open [Decisions](index.html#snowrecon-decisions) or [Japan batch](index.html#snowrecon-hokkaido-batch). Each of the 13 sites has a storm strip. Expand it for land, views, base-lift distances and operating limits. Map layers start off. T1 adds clearable land (white), T2 also allows private protection forest for skiing only (green), and T3 hatches additional permission terrain. **T3 is informational only.** No new plot, approval, rank, switch or lookup row. The forest screen cannot establish ownership or permission.

**Decision for Edmund** — At 12 riders × 6 laps, an 8 m track and 50% usable terrain, none of the 12 measured T2 footprints lasts to the next typical storm. Each supports only 1–3 whole rider-laps per day under linear scaling. V2 has no expanded estimate for HB-007. The measured base still has 2.25 days. HB-026 and HB-029 lack base estimates. The sole permission addition, HB-021, raises supply from 0.83 to 1.83 days against 15.78 days. The policy panel shows whole rider × lap examples. Required hectares and sustainable rider-laps are linear estimates at constant terrain mix, width and usable share. Extra hectares can change the measured run and need not increase V2 capacity.

**Search direction** — The [top 20](snowrecon_capacity_areas.json) rank connected private footprints by area. Nine of the 19 measured areas could support four riders × four laps under that scaling. None reaches 72 daily rider-laps. Rank 19 lacks an estimate. 赤井川村 leads by area (610.42 ha), 登別市 by days (4.78). Three areas revisit existing sites. Rank 4 shares lots with HB-001 and the HB-021 expansion, rank 9 includes the full HB-029 private footprint, and rank 17 overlaps HB-007. Counts compare final search lots with T0 and the additional T1/T2 lots separately. These leads still need the full base, return, steep, snow floor, T-bar, access and publication checks.

Use complete MOJ 2026 lots, the BST A13 and land screens, mapped adjacency up to 30 m and the existing ≤25° cat graph. Each extension needs a reachable point within 3 km of the road start and a continuous non-increasing descent into the plot on 3 m DEM1A. The union is screened for steep terrain and verified returns. Conditional graded paths stay inside the retained plot. No site reaches a municipal edge or a cap. The bounded search uses one seed per component (largest eligible lot touching a screened mesh), the road nearest its low point, 400 lots or 1,500 ha maximum, and ≥150 m reachable relief. It tests no base requirement. Of 2,837 components, 28 needed detailed evaluation before remaining area bounds fell below rank 20. Nine shortlisted footprints hit the lot cap. Alternative starts could change the order.

For full replay set a fresh external `SNOWRECON_FRONTIER_CACHE` and the Run 71 `MODEL` directory. Run `python3 scripts/snowrecon_capacity_frontier.py --index` with the pinned MOJ and spatial caches (Python 3.9, Shapely 2.0), then in the V2 environment (Python 3.11, Shapely 2.1) run the same script with `--sites verified,graded,tbar-flag` and then `--areas belt --top 20`. Use `--check` for offline validation. Additional JMA station groups, inventory digests and whole-lot roles are in `scripts/snowrecon_capacity_sources.json`. Site weather keeps the original JMA station and series. Views use the highest sampled point with the Run 71 GSI clearance test. Distances use the footprint centroid and Run 86 lift endpoints (© OpenStreetMap contributors).

## SnowRecon Run 89 · Snow normals decision

**Review snow before commissioning the five verified lookups.** The 1991–2020 edition puts all five below the recalibrated floor. Three of eight conditional sites also fail (HB-021, HB-025 and HB-031). 赤井川村 bases 3 and 4 now pass snow. Their later gates still need testing. The old snow passes at HB-001, HB-004 and HB-008 look like an artefact of G02-12. They sit on a sharp, non-physical edge in the modelled snow field. The jumps largely disappear in G02-22.

| Site | Base cell and adjacent cell | G02-12 depth (cm) | G02-22 depth (cm) |
|---|---|---|---|
| HB-001 | 63404796 and 63404795 (west) | 303 and 80 | 71 and 66 |
| HB-004 | 63405762 and 63405751 (southwest) | 252 and 76 | 101 and 63 |
| HB-008 | 63407764 and 63407753 (southwest) | 241 and 121 | 118 and 111 |

These are modelled 1 km cells. The differences between editions cannot establish how much snow a property has lost. The Decisions list and site cards show both verdicts. The conditional CSV still reflects the live G02-12 basis.

Open Japan batch → Policy decisions → Snow normals. The switch previews the two periods and leaves admission, saved ranks and exports alone. `mesh_src` defaults to `G02-12` and selects the initial comparison view. Only explicit comparison calls use `G02-22`. Layers → Snow Δ shows the annual maximum depth difference in cm on comparable opportunity cells at zoom 9 or closer. Blue means deeper and orange means shallower.

* Sources are 国土数値情報 [G02-12](https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-G02.html) and [G02-22](https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-G02-2022.html), processed from 気象庁 メッシュ平年値2010 and 平年値2020. See [KS-PS-G02 v3.0](https://nlftp.mlit.go.jp/ksj/gml/product_spec/KS-PS-G02-v3_0.pdf), PDF p.12. Join G02_001 (third-order JIS cell) to G02_058 (年最深積雪, integer cm). The new edition explicitly uses 999999 for missing data. Compare only valid pairs. Keep source files in the external snowline cache. The batch floor now includes the opportunity grid’s Wakkanai supplement (6841) and can fetch it on a cache miss. The 42 new zip hashes, specification hash and point-in-time catalogue hash are in `scripts/snowrecon_g02_22.json`.
* The Idaho anchor, stations, OSM lift-base cells, major-area criterion and bootstrap are fixed. Compare each depth with its own edition’s unrounded fit. Pass starts at threshold + SE. Ineligible v2 regions inherit v1. The [comparison file](snowrecon_floor_currency.json) gives the column order for compact cell records, all town transition counts, missing codes, site gates and map-card verdicts. The two `band_se` values give signed distance from the Shiribeshi v1 threshold in SE units, older edition first.
* Of 25,088 cells, 24,967 have both depths and 24,610 have comparable verdicts. The other 478 lack a measurement or regional assignment. Of the comparable cells, 5,569 change v1 class and 6,015 change v2 class. These counts include moves through marginal. The 17 historical floor records include a Run 78 study that inherits its trim’s gate.
* Run `python3 scripts/snowrecon_floor_bases.py` with the original MOJ and DEM caches to rebuild the historical base-cell pins. Run 86 reserved IDs are matched by whole-lot fingerprint. Run `python3 scripts/snowrecon_snowline.py --source G02-22 --fit`, then `python3 scripts/snowrecon_floor_currency.py`. Freshness and polygon checks replay both editions using pinned archives, downloading any missing zip. G02-12 consumers project out the additive fits. No plot or eligibility change follows from regeneration.

## SnowRecon Run 86 · Compare conditional sites in Plot Swipe

Open [Decisions](index.html#snowrecon-decisions) and select a site. The deck loads separately from the live shard. No policy change, ranking change or promotion occurs. The five verified sites remain in the live packet. Grading alone adds three distinct sites, grading with the T-bar flag adds seven, and adding Kamikawa v2 brings the increase to eight. No pair among the thirteen sites shares a lot or positive intersection area. The separate ski-through alternative held in Run 84 stays out of this comparison.

**Storm coverage** — All six sites with capacity figures run out before the next typical storm. HB-026 and HB-029 lack capacity estimates. Only HB-029 clears a measured view target (Furano). Its target coordinates were absent from the saved evidence, so the map omits that ray. All four flagged sites require graded construction and failed straight lift fit. Missing measurements are labelled on cards and left blank in the packet.

[Conditional lookup packet](../data/snowrecon_handoff_conditional.csv) contains 46 audited lots. HB-031 (Rusutsu) and HB-032 to HB-034 (Otaru) reserve numbers in the same whole-lot digest book as live sites. They account for 32 lots. The other 14 come from HB-021, HB-025, HB-026 and HB-029. The packet supports cadastral lookup only. Treat any sites sharing an alternative group as one choice. Group membership includes transitive connections and verified sites.

Run `python3 scripts/snowrecon_decision_deck.py --check` to compare every card and lookup row with its inputs. Omit `--check` to rebuild offline. For source replay use `--replay PATH_TO_HOKKAIDO_OSM_PBF` with the pinned MOJ 2026 archives in `SNOWRECON_MOJ_CACHE` and the existing AMX and G02 caches. Replay uses the hand-off auditor in preview mode and saves the lot reconciliation, snow cells and lift endpoints in `scripts/snowrecon_decision_proof.json`. The privacy checker pins this evidence, the packet, the rendered examples and the deck payload.

Lift distances use the plot centroid and the unique endpoint of each recorded floor-check way in its base cell (© OpenStreetMap contributors). Nearest resort distance uses the Run 71 boundary measure. G02 snow depth refers to the recorded run bottom or, for flagged sites without a station point, the graded track bottom. These contextual values do not change the original gate tests. Maps use GSI imagery and sight-line evidence. Slope shading is illustrative.

## SnowRecon Run 85 · Iwate stays on registry hold

**No municipality reached the 90% match requirement.** The highest was 八幡平市 at 56.37%. No terrain scan, HB-H allocation or policy preview followed. This result measures source coverage and says nothing about how many suitable slopes exist.

| Municipality | Public-coordinate lots / all | G02 v1 / v2 cells | Lots touching v1 / v2 cells | Matched / A13 09 | A13 10 agreement | ≥50% overlap |
|---|---:|---:|---:|---:|---:|---:|
| 03201 盛岡市 | 199,628/379,344 (52.62%) | 0 / 4 | 0 / 55 | 53/33,556 (0.16%) | 52/53 (98.11%) | 17/20 |
| 03214 八幡平市 | 159,482/173,299 (92.03%) | 59 / 301 | 0 / 6622 | 20,836/36,962 (56.37%) | 19,956/20,836 (95.78%) | 15/20 |
| 03216 滝沢市 | 78,200/80,732 (96.86%) | 0 / 20 | 0 / 48 | 0/12,900 (0.00%) | — | — |
| 03301 雫石町 | 95,510/103,433 (92.34%) | 139 / 264 | 46 / 1017 | 10,463/24,913 (42.00%) | 9,740/10,463 (93.09%) | 15/20 |
| 03302 葛巻町 | 42,886/43,194 (99.29%) | 16 / 53 | 1106 / 1827 | 0/19,532 (0.00%) | — | — |
| 03483 岩泉町 | 66,249/66,249 (100.00%) | 24 / 141 | 1 / 3646 | 1/36,286 (0.00%) | 1/1 (100.00%) | 1/1 |

The denominator includes every public-coordinate MOJ 2026 筆 intersecting A13 09, including boundary touches and records that cannot supply a usable key. Arbitrary-coordinate sheets enter only the archive totals. G02 cell counts use Run 62’s Tohoku screen on N03 municipality boundaries. A lot touching one of those cells has not passed a site snow test.

Within each town SnowRecon matches unique locality and lot keys. It normalises width, optional leading 大字 and branch separators. The three number fields may each contain separate branched numbers. Blank locality, nonnumeric, ambiguous and omitted numbers cannot establish a match. One lot can match many forest subcompartments. Agreement compares any protective designation against A13 10 intersection on matched lots only. A reproducible sample takes the 20 smallest SHA-256 hashes of normalised whole-lot geometry per municipality, or all matches if fewer. The union of linked 林班/小班 polygons must cover at least half the lot in JGD2011 zone 10. Missing blocks count as zero. These checks cannot certify exact boundaries.

**Live map** — In Honshu, HON-005 and HON-028 show the 八幡平市 hold. Layers → Forest check displays national and protected A13 intersections and numbered MOJ lots where present. HON-033 falls in 北秋田市, outside the source. There are no validated prefectural polygons to display. No forest-register row or per-lot classification is published.

**Sources and permission** — SnowRecon processed [岩手県森林整備課, 森林簿 and 森林資源管理図](https://www.geospatial.jp/ckan/organization/iwate-shinrin) under [PDL 1.0](https://www.digital.go.jp/resources/open_data/public_data_license_v1.0) and the [Iwate supplement](https://www.geospatial.jp/ckan/dataset/iwate-sinrin-open). Attribution and a processing credit are required. These planning records cannot establish title, rights or boundaries. The [official code table](https://www.geospatial.jp/ckan/dataset/sinrinbo_code) defines the two public categories in §6. The §31 sharing indicator describes contract type only. The R7 revision is used for 岩泉町.

Run `python3 scripts/snowrecon_iwate_shinrinbo.py --licence --codes --join --validate` with Run 62 sources and an external `SNOWRECON_IWATE_CACHE`. The builder verifies both licence documents and the code table before using any register. Source URLs and hashes are in `scripts/snowrecon_iwate_sources.json`. Run `python3 scripts/snowrecon_batch.py --region honshu --leads HON-005,HON-028,HON-033 --scan tohoku-resorts --prefforest iwate` for the holds. This is a coverage check only. A changed source or newly qualifying municipality requires review before any clearance.

## SnowRecon Run 84 · Decide whether a surface lift is essential

**Decision for Edmund** — Should a failed straight T-bar fit exclude a site when a feasible road-to-top cat route exists? The live setting stays `tbar_role = "gate"`. A flag alone adds nothing. If graded construction is acceptable, the flag adds one Rusutsu and three Otaru assemblies. These are local previews only. A future policy decision and publication run would still be needed for hand-off.

| T-bar | Return | Current floors | Kamikawa v2 |
|---|---|---:|---:|
| Gate | Natural | 5 | 5 |
| Flag | Natural | 5 | 5 |
| Gate | Graded allowed | 8 | 9 |
| Flag | Graded allowed | 12 | 13 |

Open **Japan batch → Policy decisions → Lift fit**. The four maps show complete MOJ 2026 lots, a proposed graded track, the feasible cat route and one rejected straight lift. GSI DEM rays test the resort and Yōtei without trees or structures. None meets the 5 m clear-view margin. The map slope layer is illustrative. The gates use DEM1A.

Eight Run 82 T-bar stops comprise two study summaries and six whole assemblies. Each terminal outline is matched to its archived XML lot hashes. Date spans Date and Sobetsu. The separate Otaru ski-through case requires another policy and overlaps a base-only site. Both remain held. The other four pass the full-coverage BST terrain checks, parcel, forest, municipality, land use, permit, snow, road, cat and audit checks. The XML audit runs without writing neighbor files. No HB numbers are allocated.

The failed lift shown is the highest-gain pair, with access distance breaking ties, after applying as many length, gain and average limits as possible. The explanation tests those limits, clearance, pitch and cross-slope in that order. Other pairs can fail differently. Cat efficiency divides route km by hundreds of metres of skiable vertical, using the lower 3 m / 5 m graded result here. All feasible route edges are already limited to 25°. Efficiency breaks ties after the Run 71 inputs and before the fingerprint. Ranks apply within this preview.

Rebuild with `python3 scripts/snowrecon_tbar_decision.py --scenarios gate,flag --graded off,on` using the Run 78/80 MOJ, OSM, administrative, land-use, forest, elevation and floor sources. The seed manifest records the study and trim ordinal from the Run 82 replay, the whole-lot hashes and Run 71 weather evidence. The ski case comes from the one-parcel search. Pass `--model PATH` to compare station series and V2 measurements with the pins. Run the polygon and privacy checks before publishing. Review any changed measurements or 375 px screenshots before updating the privacy hashes.

## SnowRecon Run 83 · Keep the 道有林 check

[54 municipalities, six GSI overlays and the conditional lookup packet](evidence/run83/index.html)

**Stop at calibration.** No new basis, switch or eligibility scan. Keep the registry check on forested slopes. H is unsimplified A13-15 layer 09 minus the regional 2014 subcompartment union buffered outward 15 m. Clip to N03 2026 municipal boundaries in EPSG 2453 (後志) or 2454 (胆振 and 上川). Each town fingerprint covers all its H patches together, using normalized WKB.

- A failed. Nine of 30 unlisted municipalities have a patch above 5 ha, including 岩内町 and 下川町 above 1% of 09. The same 5 ha threshold defines coherent presence in listed towns. 23 of 24 met it. 苫小牧市 is listed but has zero in the later statistics.
- B passed in all eight target towns. H is within ±20% of [北海道林業統計 table 7](https://www.pref.hokkaido.lg.jp/sr/sum/kcs/rin-toukei/06rtk.html) as of April 2025. This comparison spans a decade and cannot validate individual boundaries.
- C is descriptive. 76,486 of 92,023 ha coded 11–27 overlap layer 10. Layer 10 covers 708,509 ha across these towns, including land outside this inventory. One polygon lacked a workbook match and five workbook keys lacked polygons. Keep A13 10 authoritative.

**道有林 check only** · No current HB assembly qualifies. Legacy outlines lack complete XML replay. The separate 蘭越町 packet replays the five Run 75 MOJ references. Only the ski-through lot intersects H (33.17 m²). All remain unverified and need the graded decision too. Never commit registry replies.

Derived from [北海道水産林務部 民有林小班区画及び森林資源データ (2014)](https://www.geospatial.jp/ckan/dataset/2014minyurinshp) (CC BY), MLIT A13 and N03, MOJ 2026 and GSI seamless photos. Only aggregate measurements and patch digests leave the forest cache. Rebuild with the reviewed A13 and N03 archives in `A13_DIR`, using `python3 scripts/snowrecon_minyurin.py --calibrate --zones 03,04,08`. Keep `MINYURIN_CACHE` outside the checkout. The preview command must refuse before any scan.

## SnowRecon Run 82 · Natural return calibration

**Keep the pixel test.** A 30 m fall-line test recognised 3 of 48 mapped easy or intermediate runs. The current method recognised none. Neither result establishes that a site is unsuitable for skiing. Many easy runs are gentler than the required band and mapped runs can traverse the fall line. No change to the 150 m median, 135 m lower quartile, 100 m steep veto, policy or hand-off.

| Full DEM1A sample | Rows | Pixel passes | 30 m passes |
|---|---:|---:|---:|
| Easy | 14 | 0 | 0 |
| Intermediate | 34 | 0 | 3 |
| Advanced | 23 | 1 | 1 |
| Low relief in Runs 76 and 80 | 26 | 0 | 0 |
| Rice-field bench proxy | 7 | 0 | 0 |

Offer the alternative only if the pixel test misses ≥30% of positives, the segment test recognises ≥80%, and its negative pass rate exceeds the pixel rate by ≤5 percentage points. The middle condition failed. Both methods passed 1 of 56 controls. Overlapping pistes and repeated terrain mean these are measurement counts, not independent samples.

[Paired measurements and policy scenarios](snowrecon_return_scale.json) use the pinned Hokkaido OSM extract and four established ski areas with reviewed winter-sports boundaries (Niseko, Rusutsu, Furano and Kiroro). Operating status is inferred from those areas and active mapped downhill tags, without a live lift check. Select open line ways by midpoint, deduplicate identical corridors and require ≥150 m absolute endpoint drop. Of 312 ways, 311 corridors were distinct and 71 met the drop and coverage requirements. Buffer 15 m on each side. For farm controls use closed terraced or rice polygons of at least 0.000001 square degrees, ≥50% of DEM pixels flatter than 5% grade and ≥50 pixels above 35% grade. These low-relief controls are a proxy for benches. A separate synthetic terrace test supplies high relief.

Both measurements use 2, 3, 4 and 5 m grids with four origins each. From each centre M1 chooses the steepest bilinearly sampled endpoint among 16 bearings at exactly 30 m, before testing 15–25° pitch and whole-chord containment. A turn can span two bearing bins (45°). Each chord must continue forward relative to the first. The comparison measures return only. The steep test is identical on all grids.

Open **Policy decisions → Return test** for ten [GSI aerials](https://maps.gsi.go.jp/development/ichiran.html) with edited [OpenStreetMap](https://www.openstreetmap.org/copyright) corridors. White marks the buffer, amber the pixel patch and cyan the segment path on the reference 3 m grid. The table uses all 16 grids.

**Five verified today.** Graded return alone adds HB-021, HB-025 and HB-026. Kamikawa v2 alone adds none. HB-029 needs both grading and Kamikawa v2, bringing the combined preview to nine verified. Ski-through, outside-A13, owned access and bounded gaps add no verified plots in this replay. These are device previews only. No policy, HB identities, scores, ranks, verified plots, outlines, shards or hand-off data changed.

Run 82 recomputes all 64 subsets of those six choices against full DEM1A measurements from Runs 73–80. Rows count measurements, including repeated sites. The Run 75 outside-A13 search had no assembly reach DEM1A. Bounded gaps cannot change full surfaces. Three 美瑛町 assemblies clear the Kamikawa v2 snow floor but have only 12.54–103.50 m relief. The Run 77 Niseko variants stay on registry hold, even with grading. The replay includes the winning growth trial. Run 79 reuses each full attempt from the stamped station report. None has an eligible owned route. Unfinished terrain and unmeasured extensions are outside this comparison.

Reproduce with the Run 80 source environment, pinned Hokkaido PBF, resort boundaries and checksum-verified MOJ 2026 archives for all cohorts. Run `python3 scripts/snowrecon_return_scale.py --aerials` to rebuild the measurements and edited GSI photos or omit `--aerials` to reuse the images. Run `python3 scripts/snowrecon_return_scale.py --check` offline. The privacy check pins the reviewed report payload and photos separately from input stamps.

The replay covers 156 full-DEM1A measurements, including local studies, terminal trims and repeated sites. It adds no confirmed plot under any of the 64 scenarios. Each of the 17 Run 80 studies and eight one-parcel backups got its original slot before grading trials. Of 120 slots, the remaining 95 went to 14 伊達市 trials and 27 trials for each of three 小樽市 study areas. All 81 Otaru attempts stopped at T-bar. Their last tested trims had road distances of 199.55, 221.53 and 17.60 m. Further expansions remain untested. The report counts one terminal trim per search and records expansion counts on its study. The tile totals were 630 of 1,500 in Run 80 and 1,220 of 1,500 in Run 78.

The strongest immediate decision is whether to allow engineering a graded track inside the clear base. It changes the preview from five verified to eight without a snow-floor change. Decide Kamikawa separately for the ninth. Keep the 30 m option out of policy pending stronger evidence.

## SnowRecon Run 80 · Proven towns

[Eleven-town funnel](../data/snowrecon_pipeline_r80.json) · [Japan batch](index.html#snowrecon-hokkaido-batch)

**No new plots.** The screen resolved 385 limited and 322 unknown cells. Forest excluded 344, parks 19 and road distance 104. Of 240 active targets, 180 were open and 60 needed parcel resolution. The 195 formerly limited targets could overlap historical searches. Only 45 came from previously unknown cells. Keep this funnel separate from historic totals.

The pinned MOJ 2026 scan counted 85,989 lots, 307 bases and 33 grown assemblies. Six had partial LiDAR coverage and one failed geometry. All 26 with complete coverage cleared road distance, 19 cleared snow and seven cleared relief. None passed return. The last seven were in 伊達市 (three) and 小樽市 (four). No graded-only pass reached the end of the funnel. The five verified plots and the pending policy decisions stand.

| Town | Limit + unknown | Targets | Bases | Grown | Full DEM1A | First stage with no survivors |
|---|---:|---:|---:|---:|---:|---|
| 伊達市 | 117 + 0 | 89 | 196 | 13 | 11 | Return |
| 小樽市 | 85 + 0 | 49 | 72 | 12 | 11 | Return |
| 登別市 | 46 + 0 | 8 | 11 | 2 | 1 | Relief |
| 室蘭市 | 7 + 0 | 5 | 7 | 4 | 2 | Snow |
| 白老町 | 7 + 0 | 0 | 0 | 0 | 0 | Forest |
| 余市町 | 4 + 0 | 1 | 0 | 0 | 0 | No lots |
| 札幌市 | 53 + 222 | 25 | 2 | 0 | 0 | Adjacency |
| 古平町 | 29 + 54 | 15 | 3 | 0 | 0 | Growth below 3 ha |
| 神恵内村 | 15 + 46 | 33 | 10 | 2 | 1 | Relief |
| 泊村 | 18 + 0 | 13 | 5 | 0 | 0 | Growth below 3 ha |
| 積丹町 | 4 + 0 | 2 | 1 | 0 | 0 | Adjacency |

### Terrain-first components

The #138 stage used the same 240 target cells and rebuilt 33 BST base centroids. It searched within 1 km of those centres and qualifying Run 74 parents. Existing HB lots were excluded before building components. Whole lots are required for any trim. This search overlaps the BST inventory.

| Town | Lots after HB exclusions | Groups | ≥3 ha | ≥150 m | Local studies | Full DEM1A | MSR pass | Stops | Ski-through tests | Published |
|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|
| 伊達市 | 22739 | 849 | 197 | 32 | 9 | 6 | 0 | 3 coverage, 6 return | 2 | 0 |
| 小樽市 | 47079 | 1986 | 72 | 11 | 5 | 4 | 0 | 1 coverage, 4 return | 6 | 0 |
| 登別市 | 509 | 19 | 11 | 1 | 1 | 0 | 0 | 1 coverage | 0 | 0 |
| 室蘭市 | 2451 | 58 | 7 | 1 | 1 | 0 | 0 | 1 coverage | 0 | 0 |
| 白老町 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — | 0 | 0 |
| 余市町 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — | 0 | 0 |
| 札幌市 | 11377 | 141 | 2 | 0 | 0 | 0 | 0 | — | 0 | 0 |
| 古平町 | 391 | 19 | 3 | 0 | 0 | 0 | 0 | — | 0 | 0 |
| 神恵内村 | 1119 | 62 | 10 | 4 | 1 | 0 | 0 | 1 coverage | 0 | 0 |
| 泊村 | 272 | 30 | 5 | 1 | 0 | 0 | 0 | — | 0 | 0 |
| 積丹町 | 32 | 8 | 2 | 0 | 0 | 0 | 0 | — | 0 | 0 |

The 50 groups meeting area and relief thresholds would require 2,752 tiles for complete windows. 33 groups had no qualifying local study. The local search used 481 of 1,500 tiles and 25 of 120 measurement slots. Seven of the 17 local studies lacked usable coverage. The other ten and all eight one-parcel ski-through tests failed natural return. No study hit the budget and none reached the trim stage. The original Run 78 belt measurements are unchanged.

### Station replay

The [station report](snowrecon_restation.json) covers nine historical road stops, six from the near-miss inventory and three from the Run 76 belt. None belongs to these eleven towns. All 26 fully covered Run 80 BST assemblies passed road access, and no component reached that gate. No station qualified. All five controls and every measurement match the merged Run 79 report.

### Replay

Replay with the Run 76 source caches and the Run 71 scoring model. Set `RANK_PYTHON` to a Python 3.10+ interpreter with Shapely 2.1+ and optionally set `SNOWRECON_RANK_PYTHONPATH` for its dependencies. The default town list fixes the order shown above. The BST stage uses `--targets-since v3` to select this cohort on repeat runs. The Run 78 component stage uses the same resumed windows. The station stage calls `snowrecon_batch.py --region hokkaido --restation road --all-road`. The report counts the global road inventory once and records the matching row count in each town. The BST stage delegates publication eligibility to the shared policy verdict, including graded returns.

```sh
python3 scripts/snowrecon_pipeline.py --model "$MODEL" --rank-python "$RANK_PYTHON"
python3 scripts/snowrecon_merge.py
python3 scripts/shards.py rebuild-view
python3 scripts/snowrecon_guard.py consistent
```

## SnowRecon Run 79 · Return station road check

**No new HB plots.** Five verified plots and eight hand-off lots remain unchanged. The [station report](snowrecon_restation.json) records six historical road misses, three Run 76 road stops and the five controls. The batch policy panel shows rejected trials separately from eligible stations. Toggle graded return to see 留寿都村.

The original six distances use the coarse DEM run bottom. Run 76 already used the native 3 m clear-base minimum. All comparisons use main’s pinned eligible OSM roads. The recheck reconstructs whole lots from the checksum-pinned MOJ XML. It requires full DEM1A coverage, an MSR median of at least 150 m and lower quartile of at least 135 m. Each edge-connected 15–25° component with 150 m drop supplies its lowest cell. At least 12 distinct grids must agree within 10 m of one observed bottom. The nearest eligible station determines the unrounded 1,000 m road check, snow mesh, fixed lift foot and both cat legs. The normal scan keeps its coarse station.

**No bottom qualified.** The closest trial and the strongest cluster can be different points. For 留寿都村 the two diagnostic distances are graded endpoints at 3 m and 5 m. A dash means there is no applicable endpoint. 喜茂別町 remains registry-only.

| Row | Town | Prior road (m) | MSR median / p25 (m) | Closest trial (m) | Votes there / best of 16 | Decision |
|---|---|---:|---:|---:|---:|---|
| 7 | 壮瞥町 | 1,169.68 | 160.10 / 157.57 | 1,044.56 | 1 / 4 | No consensus |
| 18 | 留寿都村 | 1,819.26 | 63.55 / 63.14 | 1,821.93 / 1,821.64 | — | Graded preview only |
| 31 | 留寿都村 | 1,819.26 | 63.50 / 62.95 | 1,821.93 / 1,821.64 | — | Graded preview only |
| 32 | 留寿都村 | 1,819.26 | 63.50 / 62.95 | 1,821.93 / 1,821.64 | — | Graded preview only |
| 99 | 喜茂別町 | 1,752.77 | 180.31 / 179.69 | 1,747.06 | 3 / 11 | No consensus · registry only |
| 103 | 喜茂別町 | 1,742.10 | 183.18 / 179.98 | 1,741.54 | 5 / 9 | No consensus · registry only |
| Belt base 3 | 洞爺湖町 | 1,067.41 | 25.90 / 25.26 | — | — | Return below 150 m |
| Belt base 5 | 洞爺湖町 | 1,658.13 | 69.88 / 68.92 | — | — | Return below 150 m |
| Belt base 6 | 洞爺湖町 | 1,239.09 | 68.01 / 67.69 | — | — | Return below 150 m |

Road-side growth greedily adds the adjacent clear lot that brings the assembly closest to a road, up to three whole lots and 50% extra area. No eligible extension improved the 壮瞥町 footprint. Six extensions across the two 喜茂別町 seeds produced no station. Row 103 lost complete coverage on its third addition. The report labels added lots by source fingerprints. The owned-access preview is off by default. Even the closest single-grid trials exceed 1 km in a straight line, so a track confined to the assembly cannot pass.

Run `python3 scripts/snowrecon_batch.py --region hokkaido --restation road --all-road` with the existing source caches, then run the hand-off audit, policy report, merge and consistency checks. If a future replay adds HB rows, refresh the planner ranking with its model before the audit and regenerate the dependent reports. Review the source evidence before refreshing the privacy fingerprint.

## SnowRecon Run 78 · Terrain-first assemblies

**No new verified or candidate plots.** The [town funnel](snowrecon_components.html) and [measurements](../data/snowrecon_components.json) cover 471 active-floor cells plus a one-cell halo. Five of the eleven towns had no qualifying cells. Whole MOJ 2026 lots had to be inside the unlisted N03 town, clear of A13 08/10 and agricultural exclusions, and pass the land-use and mapped ski checks. Connectivity uses the batch road and creek rule. Coarse relief uses all interior z15 raster centres, with the actual DEM5A or DEM10B source recorded for each local study.

The 88 groups meeting 3 ha and 150 m coarse relief would need 5,596 distinct DEM1A tiles for full windows. Run 78 therefore fixes the search to 1 km around historical base centroids and qualifying Run 74 parents in the active towns. The 33 local parts came from 30 groups. Another 58 groups had no qualifying local test. Of the 33, 18 lacked usable coverage and 12 failed natural return. Three passed return. In 赤井川村 the 33-lot trim failed geometry and the 225-lot trim had marginal snow despite a 198.66 [198.31] m return. A 50 m buffer around the return in 共和町 selected one complete 65.3273 ha lot. Its median [p25] was 171.85 [170.78] m, but road distance was 1,250.18 m and steepness reached the excluded 100 m threshold. Seventeen one-parcel ski-through tests yielded sixteen return failures and one coverage gap. The run used 1,155 tiles and 53 measurement slots. This result leaves unmeasured terrain open.

Run `python3 scripts/snowrecon_components.py` with the same caches as Run 74. Use `--regression` to reproduce the 47 historical verdicts and `--replay-grown 赤井川村` to compare 14 historic chains with the clear component around each base. The latter uses each complete historical base even beyond the active window. Protected ski-through lots cannot count as clear base. [Replay fingerprints](../scripts/snowrecon_component_seeds.json) identify whole XML lots using the hand-off audit digest. The regression rebuilds the assemblies from the resumed windows of merged Run 76 commit `4e4504c402aa767073dddc305f369b2f1b83ff02` using the pinned XML and BST assembly order. Ordinals are local to each town. A changed role, missing lot or changed verdict stops the replay.

Only complete trimmed lots can enter publication. Rerun ranking, hand-off audit, policy report, merge, view rebuild and consistency checks before release. Keep the static funnel in sync with the measurement report. Component trims require complete DEM1A even when bounded gaps are enabled for BST.

For opportunity and target fingerprints, the non-HB cards use listing age on 2026-12-27, the date implied by every first-seen date and age at 4e4504c4. The daily listing refresh advances that field without changing terrain inputs. The full live shard hash is still checked before projection. Every other upstream card field remains in the grid fingerprint.

## SnowRecon Run 77 · Priority belt replay

**Publication is off by default.** The replay measures the proposed boundary rule for diagnostics. The normal single-town screen remains in effect. Only an explicit `allow_near_miss_replay` value of `true` in the policy file permits `replay-access` or `replay-boundary` publication. A mixed-town plot also requires the boundary lane. The flag does not waive any terrain or registry check.

**15 rows, zero additions.** The archived misses carry summaries only. Rebuild complete numbered lots across all sheets of the SHA-256 checked 2026 MOJ municipality archives, then require one unique assembly matching every historic field. Eight Niseko single/pair variants and one seven-lot assembly all map to ニセコ町. The old 50 m N03 edge exclusion explained their boundary holds. The replay checks each source municipality against the lot centroid, limits the union to two municipalities and keeps any listed town on registry hold. The nine variants overlap and do not represent nine independent sites.

* Six road misses remained beyond 1,000 m. The closest was 壮瞥町 at 1,169.68 m OSM and 1,171.56 m GSI. Its DEM1A return was 160.10 m median and 157.57 m p25.
* Five Niseko variants lacked complete DEM1A. Four others measured 115.26 m median, below 150 m. Up to three additional clear lots did not recover a qualifying natural return.
* Four Niseko and three 留寿都村 variants passed both graded grids. Registry clearance or access still blocks each. The 2 km cat proposal is off. None of the six approaches proved continuous coverage by eligible whole lots along the measured route. This is a test of those paths, not proof that all other alignments are impossible.

Use the [GSI road manifest](../data/snowrecon_gsi_rdcl_manifest.json) with the z16 experimental_rdcl GeoJSON layer. Each value is a SHA-256 of the raw response or a 404 marker for a missing tile. The mixed 市区町村道等 category does not establish public status. Exclude it and その他. Accept only in-use 国道, 都道府県道 and 市町村道. Keep the display road layer unchanged.

Run with the Hokkaido source caches and optional SNOWRECON_MOJ_CACHE containing the original named archives. The replay prints the evidence by zero-based near-miss index. After a change, rerun ranking, audit, policy report, merge and consistency checks as below.

```sh
python3 scripts/snowrecon_batch.py --region hokkaido --replay-near-misses road,boundary --towns 留寿都村,壮瞥町,喜茂別町,ニセコ町,蘭越町,倶知安町,洞爺湖町,仁木町,赤井川村
```

## SnowRecon Run 76 · Priority belt

[Municipal funnels and three GSI overlays](evidence/run76/README.md) · [Japan batch](index.html#snowrecon-hokkaido-batch)

**713 cells resumed, zero new candidates.** All 520 limited and 193 unknown cells in nine unlisted towns were resolved. The screen found 315 open and 87 open except parcels. Forest blocked 248, parks three and road distance 60. Of 402 cells sent to the whole-lot scan, 276 passed the active floor and 126 belonged to the Kamikawa v2 preview. The historical windows already covered the 342 formerly limited cells. Only 60 came from previously unknown screens.

The 70,046 MOJ lots yielded 437 clear bases of at least 3 ha and 47 uphill assemblies. Eight reached the return check and none passed. 赤井川村 base 3 had a 198.66 m median return but marginal snow at its low point (155 cm against the 159.41 cm pass threshold). No new HB IDs, parcel references or ranks. The five verified plots and eight hand-off lots remain unchanged.

The v3 target file retains the v2 lists under `v2` so historical windows and base ordinals remain reproducible. Each resumed row records its prior screen. The checker reconstructs and fingerprints all 25,056 v2 rows. The 4,000-cell run cap allows five full 800-cell passes, with 1,200 parcel tiles and 600,000 encoded input bytes per pass, 6,000 tiles and 3,000,000 input bytes overall. The published grid still has a 600,000-byte cap. Only the opportunity screen uses the DEM5A to DEM10B fallback. Use the reviewed AMX cache, Hokkaido source archives and OSM extract. Set `SNOWRECON_BST_EVIDENCE` to an external directory for optional geometry and measurement exports.

```sh
towns=留寿都村,赤井川村,共和町,仁木町,壮瞥町,洞爺湖町,上富良野町,美瑛町,富良野市
python3 scripts/snowrecon_opportunity.py --municipalities "$towns" --resume limit,unknown
python3 scripts/snowrecon_opportunity.py --check
python3 scripts/snowrecon_batch.py --region hokkaido --mode bst --towns "$towns" --targets-since v2
python3 scripts/snowrecon_handoff_audit.py
python3 scripts/snowrecon_policy_report.py
python3 scripts/snowrecon_merge.py
python3 scripts/shards.py rebuild-view
python3 scripts/snowrecon_guard.py consistent
```

Repeating the resume skips completed rows. With the full nine-town list the BST command selects the resumed cells automatically. Use `--targets-since v2` for a diagnostic subset. Only the complete belt run records its funnel.

## SnowRecon Run 75 · Listed Hokkaido towns

[Three GSI aerials and conditional registry packet](evidence/run75/index.html) · [Japan batch](index.html#snowrecon-hokkaido-batch)

**No new HB plot.** All 76 unresolved deck outlines intersect the 2015 MLIT A13 forest area plus 30 m. The forest records are unchanged. Of 2,474 mesh cells in eight towns, 13 were wholly outside, 1,334 partly outside and 1,127 inside. Eleven whole cells failed relief and two failed snow. Only 319 partial cells reached parcel review. None is promoted to an open cell.

The Run 75 refresh retains the 713 Run 76 resume results. The 32 new N03 mesh centres extend the full grid to 25,088. For historical v2 replay, exclude only those 32 centres and restore the listed-town screen on the other 2,442 cells. The checker still requires the original 25,056-cell fingerprint. Use the pinned requirements for DEM1A replay.

The reviewed batch windows, including their 1 km surroundings, returned 92,647 MOJ 2026 lots. Of these, 18,407 lay beyond the margin and 6,169 passed the base filters. The 33 connected groups of at least 3 ha yielded no Run 61 downhill chain meeting the area and relief thresholds. No eligible protection forest survived for ski-through. No assembly reached DEM1A. Eight audited parcel rows still represent five plots.

For listed towns, use the 2015 envelope only as a negative screen. A whole parcel must be more than 30 m from all three raw layers (07, 08, 09). Apply the same test independently to ski-through land. Retain the national, protection and agricultural exclusions. The olive map hatch is clipped to the plot vicinity and simplified for display only. Title still needs confirmation. If the DOP archives return, run the polygon recovery below and investigate any contradiction before publication.

The `accept_a13_outside` policy flag defaults to false. Outside parcels remain unverified unless that screen is explicitly accepted. Assemblies with ski-through also require `allow_skithrough`. Graded returns and bounded gaps retain their separate approvals. The basis stays in the plot evidence (`doyu_basis`) and the existing CSV layout is preserved.

The separate 蘭越町 review is conditional on both registry confirmation and graded return approval. Its CSV contains only MOJ references, roles, overlap areas and status. Keep registry findings out of this repo.

```sh
towns=ニセコ町,倶知安町,真狩村,喜茂別町,京極町,蘭越町,豊浦町,南富良野町
python3 scripts/snowrecon_forest.py
python3 scripts/snowrecon_forest.py --registry-review
python3 scripts/snowrecon_opportunity.py --municipalities "$towns"
python3 scripts/snowrecon_batch.py --region hokkaido --mode bst --doyu-mode outside --towns "$towns"
python3 scripts/snowrecon_handoff_audit.py
python3 scripts/snowrecon_policy_report.py
python3 scripts/snowrecon_merge.py
python3 scripts/shards.py rebuild-view
python3 scripts/snowrecon_guard.py consistent
```

## SnowRecon Run 74 · Whole-lot trims

**No new HB plot.** The [three GSI aerials](evidence/run74/index.html) show rejected combinations. Of 42 protection-forest parents, 31 reconstructed within 5%, five went through the approximate-outline fallback and six had no majority lot. 9 parents had a connected base of at least 3 ha. Five yielded 61 combinations. Geometry stopped 3, existing ski use or land use (`blocked`) stopped 33, incomplete DEM1A stopped 12 and return stopped 13. HR-N1 in 蘭越町 passed floor and relief (266.20 m), but the strongest natural return was 67.67 m [66.49 m p25]. 道有林 still needs verification. There are five verified HB plots and eight hand-off rows. Policy, scores and parent cards are unchanged.

Run `python3 scripts/snowrecon_trim.py` with the existing land-use, forest, OSM, N03 and DEM caches. Optional `SNOWRECON_MOJ_CACHE` points to the pinned ZIPs by filename. Use the full archive set for the subsequent hand-off audit. The [parent funnel](../data/snowrecon_trim.json) records the best combination and counts across all attempts. `reconstruction_mismatch` means excluded from the strict pass and screened only as an approximate parent. Whole 2026 lots must be over half inside to seed the base. The outside search uses a 0.003° buffer, a three-lot and +50% cap for undersized bases, then parent-first connected ski-through up to ten lots and three times base area. Growth is greedy. A negative result applies to the combinations tested.

Run the audit, merge, shard rebuild and consistency check in that order. Future trim children stay in Japan batch and carry separate base and ski-through references. Only audited, policy-ready children can enter the CSV. A registry hold never creates a child. Use the polygon checker to replay lineage, land designations, construction containment and DEM1A gates.

## SnowRecon Run 73 · Northern Hokkaido

[13-town funnel, lift bases and GSI profiles](evidence/run73/index.html) · [Japan batch](index.html#snowrecon-hokkaido-batch)

**No new HB candidate or hand-off row.** The 5,041 added N03 mesh centres bring the grid to 25,056. All 20,015 prior cells retain their screens. In the 13 requested municipalities, 1,959 of 7,532 cells passed the active snow floor, 541 were marginal, 4,671 failed, 356 lacked a region and five lacked usable normals. The 76 open and 168 open-except-parcels cells produced 24,068 whole MOJ lots and 146 base groups. Eight had a possible ski-through neighbour and four grew uphill. The earlier 566 unknown and 251 limited cells were outside the batch. No additional relief shortcut was applied.

Three remain coverage holds. 幌加内町 base 20 had no native coverage. 枝幸町 bases 18 and 41 had 99.84% and 99.87% coverage and observed drops of 119.79 and 48.67 m. 中頓別町 base 12 had complete coverage, 40.38 m relief, 17.91 m median natural return (17.37 m p25), no qualifying graded option, 1.5 m median steep length and a road 762 m away. Its low point in 67423285 was marginal at 150 cm. The v1 pass threshold including uncertainty is 151.74 cm. Cat and T-bar checks were not reached. The three measurable assemblies passed separate shape and parcel checks. No IDs were assigned.

**North-of-44 floor evidence.** Run 112’s active OSM lift check within 30 km of the N03 centroids of 名寄市, 稚内市, 羽幌町, 幌加内町 and 枝幸町 found two passes and ten failures across 12 polygons. See the linked table for all values and OSM ways. This is evidence for policy review only. All switches remain unchanged.

Use the default AMX baseline and the reviewed Hokkaido source caches. The opportunity command validates old floor and municipality assignments and spends the stage budgets on additions. Its usage records this incremental batch. Warm the GSI dem_png z14 cache for new cells before screening. Use --fetch-mesh to retrieve missing pinned MLIT normals, including the 6841 supplement. The 2026 MOJ manifest retains the earlier municipality codes 01439 and 01488 for 幌加内町 and 幌延町.

```sh
python3 scripts/snowrecon_opportunity.py --municipalities 中頓別町,猿払村,稚内市,豊富町,幌延町,遠別町,天塩町,羽幌町,和寒町,剣淵町,幌加内町,枝幸町,浜頓別町
python3 scripts/snowrecon_batch.py --region hokkaido --mode bst --towns 幌加内町,枝幸町,浜頓別町,和寒町,剣淵町,羽幌町,遠別町,天塩町,中頓別町,猿払村,豊富町,幌延町,稚内市
python3 scripts/snowrecon_batch_rank.py "$MODEL"  # Use the Run 71 environment below.
python3 scripts/snowrecon_handoff_audit.py
python3 scripts/snowrecon_merge.py
python3 scripts/snowrecon_policy_report.py
python3 scripts/snowrecon_guard.py consistent
SNOWRECON_REPLAY_NORTH=1 python3 -m pytest tests/test_snowrecon_batch.py -k northern_source_replay
```

The explicit northern order records the complete funnel in the batch product. The historical base-only and Run 68 audit windows still include their original limit cells. Base ordinals can therefore differ between runs. For source replay, use the original municipal archives under SNOWRECON_MOJ_CACHE or allow the pinned downloads. Keep raw archives outside the checkout.

## Pending policy decisions

Run 72 covers the 18 published HB plots across Japan batch and Returns. Five are verified today. [Preview the switches](index.html#snowrecon-hokkaido-batch) · [375 px panel](evidence/run72/policy-375.png) · [Report](snowrecon_policy_report.json) · [Preview CSV](../data/snowrecon_handoff_preview.csv)

| Switch | Live default | Added verified plots | Evidence | Decision |
|---|---|---|---|---|
| Graded return | Off | 3 · HB-021 and HB-025 伊達市, HB-026 小樽市 | #122, #126 · both 3 m and 5 m LiDAR paths reach 150 m | Open |
| Kamikawa v2 | v1 | 0 alone · adds HB-029 美瑛町 with grading | #115, #122 · 6 major bases, 85 ± 13.3 cm | Open |
| Tohoku v2 | v1 | 0 | #115 · 92 major bases, 125.5 ± 8.2 cm | Open |
| Forestry laser | Off | 0 | #127 · no paired observations for calibration | Open |
| Bounded LiDAR gaps | Off | 0 | #130 · six eligible assemblies failed the return gate on both surfaces | Open |
| 道有林 registry | Hold | 0 | #121, #127 · title checks still required, 蘭越町 outside HB | Open |
| Graded + Kamikawa v2 | Off / v1 | 4 · verified 5 → 9 | HB-029 needs both changes | Open |
| Graded + both regional floors | Off / v1 / v1 | 4 · verified 5 → 9 | Tohoku adds no further plots | Open |

For Edmund, I recommend reviewing graded return and Kamikawa v2 together. Allowing a switchback inside a clearable base adds three plots. The local snow floor also lets 美瑛町 pass when grading is allowed. These four plots passed the parcel audit. Tohoku adds none here. Keep forestry laser and gap acceptance pending evidence, and require registry confirmation before treating a base as clear.

The six switches persist only on this device under `snowrecon_policy_preview_v1`. The CSV lists the 14 additional lots only. Its active floor and pending checks describe current policy. Nothing has been sent. Rebuild with `python3 scripts/snowrecon_policy_report.py` after batch, floor, forest, audit or policy changes. Use `--check` for a read-only comparison. After a decision, rerun the batch checks and Run 69 audit before replacing the live hand-off.

## SnowRecon Run 71 · HB lookup order

Japan batch defaults to planner rank. The CSV keeps the same five verified plots
and eight lots. Four labelled candidates still need policy approval and nine
other plots fail the return gate. None of those 13 goes into the CSV.
Within each group, prefer a clear GSI terrain ray within 25 km of a resort,
then lower 5 km distance band, capacity lasting to refill (yes, no, unknown),
higher median multi-scale return, shorter road distance and finally HB ID.
Missing storm intervals sort last within a band. No score or gate changes.

Distances run from the outline centroid to the nearest OSM ski-area boundary
(Niseko, Rusutsu, Furano or Kiroro). The two rays run from 1.7 m above the
highest plot cell to that area's highest cell and the highest cell within 1 km
of Yōtei's volcano node. Both targets are tested even beyond 40 km. Sample
every 30 m with the existing curvature/refraction correction, using GSI DEM1A
then DEM5A and DEM10B in voids. A terrain ray needs ≥5 m minimum clearance to count.
Positive margins below 5 m are marginal and earn no preference. Only the layers
sampled at the endpoints and along the two rays appear on each card.
The planner accepts either target within 25 km of the resort boundary. The
resort-view filter specifically requires a clear ray to the resort. Trees, buildings, weather and intervening features between samples
can obstruct actual views. HB-008 has just 0.78 m modeled clearance to Rusutsu.

After a batch rebuild, run `python3 scripts/snowrecon_batch_rank.py "$MODEL"`
with the trusted V2 directory, its sibling data, Python 3.10+ with Shapely 2.1+, and a writable
`SNOWRECON_DEM_CACHE`. The V2 model uses Shapely's interleaved transform
option, unavailable in the repository's Shapely 2.0.7 environment. Use a
separate environment for ranking. Back in the normal project environment run
`python3 scripts/snowrecon_handoff_audit.py` before the merger and guard.
Only the audit step publishes the ranked CSV after checking the MOJ lots. The published station
manifest contains the snow-capable JMA entries in areas 12, 16 and 21 and
pins each selected series by SHA-256 of sorted filenames, NUL and file digests.
Use the nearest same-area station within 30 km. The V2 cache supplies daily
tables first, with missing months fetched from JMA into the snowline cache.
Review changed source digests before updating pins.

V2 storms.measure uses Dec–Mar winters ending 2016–2026, adjacent valid daily
snow-depth pairs and starts of ≥10 cm increases. The mean interval is a station
proxy. V2 terrain.measure must reproduce T84 within 1% for connected acres,
ski length and route drop before score.capacity can supply days without refill
(12 riders, 6 laps/day, 8 m tracks, 50% usable). No ski line means no capacity.
Even HB-007, the longest modeled supply at 2.25 days, falls short of three days.

## SnowRecon Run 70 · Bounded LiDAR gaps

**Keep `accept_bounded_voids` off.** The [gap map and GSI examples](evidence/run70/index.html) cover the 26 assemblies with missing cells. The [27-row audit](evidence/run70/README.md) includes the full-coverage assembly without a usable diagnosis. All 22 partial assemblies at or above 99% failed the return gate on both surfaces. Six were eligible, 16 touched the lowest base decile. Both policy settings leave five HB plots and eight parcels in the hand-off. No new HB IDs or parcel references.

Run `python3 scripts/snowrecon_batch.py --reverify` with the existing pinned MOJ, land-use, OSM and GSI caches. The CLI replays the Run 68 town and base ordinals, checks outlines, areas, coverage and DEM hashes, and writes `bounded_audit` separately from published plots. Review the per-patch areas, contacts, bounds, mask hashes and gate failures. A changed native surface needs a new coverage audit. Run the merge, guard and offline checks before publishing.

Coverage counts finite in-lot z17 pixel centres. Group touching pixels including corners and measure footprints in local UTM. Require `MIN_COVERAGE = 0.99`, a partial surface, `MAX_VOID_M2 = 2500` per patch, and no contact with the lift, graded track or lowest tenth of base elevations on either surface. Fill from the nearest finite native sample and use the larger of `MIN_DELTA_M = 5` and the maximum absolute difference from GSI dem_png z14 in each patch. Bracket the outside gradient collar separately. The z16 parent is diagnostic only. Run 68 approved no Forestry raster. An approved, paired, datum-checked GeoTIFF in `SNOWRECON_FOREST_CACHE/<sha256>.tif` needs the Forestry opt-in and a manifest calibration error in metres. When it covers the gaps and collar, use those samples with the larger of 5 m and calibration error plus 2 m.

Both scenarios repeat 16 grids, grading at 3 and 5 m, base access, snow floor, uphill extension, lift and cat routing. Two failures give a near-miss. One passing scenario gives bounded uncertain. Two passing scenarios qualify for policy review. **This is a two-scenario sensitivity test.** Opposite changes in neighbouring pixels can alter slopes, connected return paths or routing even if uniform low and high fills agree.

For a reviewed activation, set `accept_bounded_voids` to true in `scripts/snowrecon_policy.json`, reverify, then run `python3 scripts/snowrecon_batch.py --region hokkaido --mode bst` to rebuild actual candidate rows from the original MOJ parcels. The separate ski-through, grading and registry restrictions still apply. Recheck parcel hand-off before any release.

## SnowRecon Run 69 · Parcel hand-off audit

Five verified plots (HB-001, HB-004, HB-005, HB-007 and HB-008) remain ready for lookup across eight lots. The three graded candidates and HB-029 also passed the parcel checks. Their policy gates remain closed. HB-003 remains outside the hand-off.

Run `python3 scripts/snowrecon_handoff_audit.py` after batch or outline changes, then `python3 scripts/snowrecon_merge.py` and `python3 scripts/snowrecon_guard.py consistent`. The builder fetches pinned municipal ZIPs or reads their original filenames under `SNOWRECON_MOJ_CACHE`. Use the default AMX 2024 baseline. Keep source archives outside the checkout.

The audit compares normalized whole-lot shapes rounded to six decimals after checking the ZIP digest and exact lot references. It repairs a published outline only when its symmetric difference exceeds 0.5% of the matched union. It holds incomplete or mismatched assemblies, centroid offsets above 1 m and area errors above 1%. A matching shape without a confirmed number stays pending for identity review. The 2024 comparison uses Run 39's majority-overlap reconstruction. A difference above 1% flags possible re-survey for review. Seam share measures boundary length within 1 m of a z14 tile edge.

The Parcels chip reports geometry and reference checks only. The CSV also requires the existing policy gates. Run `node scripts/check_snowrecon_browser.cjs` for the 412 px deep links. Screenshots go to `HANDOFF_SHOTS` or the system temporary directory under `snowrecon-handoff`.

## SnowRecon Run 68 · Forest laser coverage

**Zero additional plots verified. Five HB sites remain verified across eight parcels.** [Coverage map and all 27 decisions](evidence/run68/index.html) · [Registry lane](index.html#snowrecon-verify-doyu) · [Source manifest](../scripts/snowrecon_forest_dem.json) · [Outline review](evidence/run68/README.md)

The 林野庁 search found no applicable Hokkaido DEM. Two open prefectural 1 m products in the relevant towns miss every assembly and HB outline. No paired observations exist, so the cross-check is unavailable and `accept_rinya_laser` defaults to false. Keep ski-through and grading off. Twenty-five DEM1A surfaces are partial, coverage is absent on every layer for 幌加内町 base 25, and 共和町 base 7 has full native coverage but no usable diagnosis. None has complete DEM5A coverage. Keep all 27 pending.

The separate 蘭越町 base 3 appears as a registry-only disclosure in Verify not-道有林. Check all five lots. No base clearance, HB number, ranking or hand-off. Natural return falls short at 91.97 m median. The 197.69 m graded option does not override that result. The five verified outlines equal their MOJ 2026 parcel unions. See the HB-004 seam and HB-008 edge notes before using older maps.

## SnowRecon Run 67 · Multi-grid LiDAR verification (historical)

**HB-003 is demoted.** Its single 3 m return was 183.33 m. Across 16 grids the median is 182.70 m and the lower quartile is 111.99 m, below 135 m. No plots were promoted. [Japan batch](index.html#snowrecon-hokkaido-batch) now has five lookup sites across eight parcels (HB-001, 004, 005, 007 and 008). All 18 HB plots have full DEM1A coverage. The 27 incomplete ski-through candidates remain pending for separate source and policy review. Review the outlines before sending the next hand-off.

Require full native DEM1A coverage and at least 150 m native relief. Area-average the native surface independently in local UTM at 2, 3, 4 and 5 m. For each resolution, the estimates use the aligned origin, half-cell x shift, half-cell y shift and both shifts in that order. The fifth estimate reproduces the former 3 m measurement stored in `return_1a` and `return_single_3m`. The shared terrain diagnostic measures connected 15–25° vertical and longest >35° run. Require natural median ≥150 m, p25 ≥135 m and steep median <100 m. An interquartile range ≤30 m marks a stable estimate and is descriptive only. Compare the CSV's `return_1a` with the next three columns for median, p25 and stability.

Both aligned 3 m and 5 m paths must yield ≥150 m for the graded option. HB-006 yielded 193.76 m on 3 m only. HB-013 yielded 193.99 and 193.56 m respectively. Grading cannot rescue failed natural plots under current policy. Construction remains confined to the clearable base for ski-through. The 3 m map evidence and existing route overlays retain their original geometry. Use the Run 65 rebuild commands below.

## SnowRecon Run 66 · Clearable base and ski-through forest (historical)

[Base + ski-through](index.html#snowrecon-bst) has **zero published plots**. All six existing lookup sites remain unchanged. Outline review remains pending.

> Strict 0 % national, protection and prefectural forest on the clearable base, with a ski-through bonus for adjacent private protection forest.

The base alone may be considered for clearing. **Ski-through means purchase or lease, no clearing, no lifts and no buildings.** National forest and 道有林 are excluded. A13 layer 10 after removing every lot with positive layer 08 overlap does not establish private title. Only an owner lookup can distinguish private from municipal (市町村有) protection forest. Do not put personal details in the data or hand-off.

Run `python3 scripts/snowrecon_batch.py --region hokkaido --mode bst` for all 20 towns. Use `--towns` for an ordered subset. Use the pinned MOJ archives, including 01439 for 幌加内町, and current N03 boundaries. The scan grows downhill from forest contacts on the clear component, then uphill through at most ten protection parcels totaling at most three times the base area. It screens one extension per component, selected by estimated height span. It does not exhaust every possible combination. Require a 30 m common edge or a mapped road or creek gap of at most 30 m. No gap is added to the property.

A modeled cat route can leave the assembly. Check access rights and permits along its full length. A cat track through 保安林 may require clearing or permits. Reject any alignment that needs clearing on a ski-through parcel.

Run 65 measures native DEM1A coverage and relief. The 3 m grid supplies the base minimum for the road and snow floor, natural return and sustained steepness across the union, the cat route from the road to the top, and base-only grading and T-bar tests. Only the four Kamikawa towns use the v2 preview. The active policy remains unchanged. BST needs explicit `allow_skithrough` approval. Graded returns and preview floors require separate approvals. Pin the first eligible BST map revision before exporting a hand-off.

The expanded Kamikawa v2 preview covers 138 cells across 美瑛町, 上富良野町, 富良野市 and 中富良野町. It includes 28 open cells, 92 limit cells and 18 cells awaiting parcel checks. The historical Run 64 preview remains open-only. The extra windows added 13 clear components of at least 3 ha and one grown assembly in 美瑛町. It passed the road and preview floor checks but had only 70.98 m of DEM1A relief.

Of 21 assemblies with enough relief after road and floor checks, none had 150 m of natural return. One 蘭越町 assembly had a 198.27 m base-only graded option. Withhold it because 道有林 status is unresolved. No ID, lot list or map is published for that assembly. Of 27 pending assemblies, 26 lacked complete native coverage and one had full coverage without a usable 3 m terrain diagnosis. The scan logs the coverage fraction and reason for each. The base number is the scan order within a town, not a lot reference.

[Run 66 funnel and GSI comparisons](evidence/run66/README.md)

## SnowRecon Run 65 · Japan terrain verification (historical)

[Japan batch](index.html#snowrecon-hokkaido-batch) has **six lookup sites** (HB-001, 003, 004, 005, 007 and 008, nine lots). HB-002, 006, 009 and 011–015 are LiDAR near-misses. All eight fall short on natural return. The four Run 64 tracks pass the terrain screen but remain outside the hand-off under current policy. All 18 published outlines have complete native coverage. Retired IDs remain reserved. Review the outlines before the next hand-off.

Use `python3 scripts/snowrecon_batch.py --reverify` for existing outlines, then run merge, rebuild-view and the consistency check below. Set `SNOWRECON_DEM_CACHE` to a writable DEM tile directory. Each plot pins the ordered z17 GSI DEM1A tile coordinates and decoded elevations including the gradient margin. Native in-lot pixel centres determine coverage and relief. A partial range is only a lower bound. Incomplete coverage or missing gradients leave coarse evidence visible and block lookup.

Area-average into 3 m cells aligned to the local UTM origin. Use the unrounded connected 15–25° vertical and longest >35° descent from the shared terrain diagnostic. Require ≥150 m relief, ≥150 m natural return and no sustained run of 100 m or more. Recompute the graded option independently on that grid with the Run 64 segment rules. A possible route does not replace a failed natural return. Keep earlier complete-grid and dual-surface vetoes. The map lines and proposed track overlay retain their original source geometry. Deltas are DEM1A minus the original DEM5A, mixed or DEM10B metrics.

## SnowRecon Run 64 · Return and floor review (historical)

Open [Return & floor review](index.html#snowrecon-returns?layers=slope,return_track). The Japan batch retains its 14 verified sites. HB-016–020 remain reserved withdrawals from Run 63. Run 64 adds four graded candidates and zero default verified sites. Graded approval alone admits HB-021, HB-025 and HB-026. Kamikawa v2 alone admits none. Both approvals together admit all four, including HB-029 in 美瑛町, the only surviving site from 28 preview cells. Its Furano view is unconfirmed. The policy file is unchanged.

For the original 53 attempts, filter `near_misses` on `failed == "return"` excluding the Run 63 registry towns and pair in order with `return_audit`. Three published, eight lacked a return, two failed N03 containment, 36 in Akita also failed the v1 snow floor and four failed LiDAR review. Growth compares connected natural vertical on strict whole-lot neighbours, up to three additions and 50% more area. Neither natural upgrade survived.

Review DEM1A coverage inside the outline at 5 and 10 m. HB-023 has no complete grid and both measured natural spans fall short. HB-027 fails steepness and natural return. Kamikawa HB-030 fails natural return. HB-022, HB-024 and HB-028 have no qualifying dual-surface track. Keep all six IDs reserved and out of handoff.

A* joins the highest and lowest eligible DEM centres inside the 5 m inset in nominal 30 m steps (±2.6 m), capped at four times direct distance. Every edge must descend 8–25° on DEM5A and across the range of tied native DEM1A samples. Reversals over 120° count as switchbacks. Inspect [HB-021](evidence/run64/HB-021.jpg), [HB-025](evidence/run64/HB-025.jpg) and [HB-026](evidence/run64/HB-026.jpg) on GSI aerial and slope. Tracks are screening hypotheses. Check access, permissions and construction feasibility separately.

After the base Japan build, replay in this order before merging cards and rebuilding the view. A policy change requires refreshing dependent products. Keep existing handoff links pinned and pin new ones only after the corresponding maps are committed.

```sh
python3 scripts/snowrecon_batch.py --upgrade-near-misses --graded-return --grow-return
python3 scripts/snowrecon_batch.py --region hokkaido --towns 美瑛町,上富良野町,富良野市,中富良野町 --floor v2-preview
python3 scripts/snowrecon_merge.py
python3 scripts/shards.py rebuild-view
python3 scripts/snowrecon_guard.py consistent
```

## SnowRecon Run 62 · Honshu

The full Japan rebuild against main `22f1476a` used the merged Run 59 targets and policy. All 14 Hokkaido sites, their 34 lots, 33 near-misses and published files were byte-identical to main. Both Honshu leads and the municipality funnel matched the reviewed run at `65d11a17`. The two leads are diagnostics in `data/snowrecon_batch.json` under `honshu_leads`. Neither is a verified base. The active Tohoku mesh policy is v1 (229.40 ± 5.22 cm). V2 (125.5 ± 8.22 cm) is diagnostic. Run 59 v2 target buckets on the Hokkaido side do not change the Tohoku floor policy.

* [HON-003 aerial](evidence/run62/HON-003.jpg) · A12 excluded two of four numbered whole lots. The two remaining lots (鳥海町猿倉字伐留 64-2 and 鳥海町猿倉字奥山前 5-13) have no A13 08/10 overlap. Land use is `none` and the permit tier is `standard`. Their disconnected 8.7927 ha span 147 m with 72 m of connected return. The two-lot diagnostic passes cat access and fails T-bar. V1 fails and v2 passes. A separate manual check of the connected component containing both lots found 19 lots, 149 m of relief and the same 72 m return under the Run 61 shared-edge and mapped-gap rules.
* [HON-027 aerial](evidence/run62/HON-027.jpg) · Neither disused OSM lift buffered by 50 m intersects a georeferenced numbered 2026 MOJ lot. The original OSM lead fails v1 and passes v2. There is no parcel verdict. Images use [GSI seamlessphoto](https://maps.gsi.go.jp/development/ichiran.html), with MOJ or [OpenStreetMap](https://www.openstreetmap.org/copyright) overlays added for this check.

The N03-clipped 3 km search around HON-005/028, HON-003 and HON-033 used 54 z14 windows. HON-027 used two more. The deepest G02 observation among 714 JIS cell centres within 15 km of station 3647437876 was 115 cm. No cell in the disk met either threshold. The independent town-wide 雫石町 search covered all 264 of 611 cells reaching the v2 threshold, including all 139 reaching v1. These cells occupied 111 additional tiles. The final floor gate uses the actual base and the policy uncertainty band.

No new sites qualified. The Honshu phase took 492.3 seconds across 167 tiles and covered 20,107 numbered lots. After parcel gates and prior outlines, 9,936 remained. All 37 distinct assemblies reaching 150 m relief are in `near_misses` with `region: Honshu`. The first failed gate is recorded even if multiple gates failed. Null cat or T-bar means the check was not reached.

| Municipality | Tiles | Lots | Eligible | Components + backup attempts | Distinct ≥150 m | Binding gates |
|---|---:|---:|---:|---:|---:|---|
| 八幡平市 | 22 | 779 | 212 | 43 + 0 | 0 | 40 short relief, 3 no DEM |
| 由利本荘市 | 16 | 5,059 | 1,339 | 209 + 5 | 9 | 8 short returns, 1 sustained steep |
| 北秋田市 | 16 | 13,545 | 8,181 | 534 + 27 | 28 | 28 short returns |
| 雫石町 | 111 | 724 | 204 | 25 + 0 | 0 | 23 short relief, 2 no DEM |
| 滝沢市 | 0 | 0 | 0 | 0 | 0 | No qualifying cell in the station disk |
| 盛岡市 | 0 | 0 | 0 | 0 | 0 | No qualifying cell in the station disk |
| 山ノ内町 | 2 | 0 | 0 | 0 | 0 | No numbered lot in the corridor |

One Yurihonjo backup repeated a primary union. The 36 first failures on return comprise five primary and 31 backup attempts. The steep assembly also had only 33 m of return. The longest return was 136 m in Kitaakita. All 37 failed the active v1 snow gate. V2 yielded eight passes, one marginal and 28 failures, so changing the policy alone would not qualify a site.

### Run 81 · Scoped SnowRecon inputs

Run `python3 scripts/snowrecon_stale.py` to list stale products, changed inputs and rebuild commands in dependency order. The command is read-only. When HEAD or origin/main matches the recorded digest it also names changed policy keys or batch sections. Recheck after each rebuild to catch newly changed downstream inputs. Premerge runs this check before the merger and guard.

Use `snowrecon_inputs.policy()` for policy reads. Use `snowrecon_inputs.encode_policy(values)` for sorted JSON with one key per line. Keep the empty `regions` block on two lines so insertions on either side merge independently. The loader rejects undeclared keys and noncanonical formatting. Declare each consumed switch in `POLICY_READS` and its default in `POLICY_DEFAULTS`. The required floor settings keep their historical encoding. A default-off addition contributes no bytes to a stamp. Independent additions at separate lines can merge automatically. Edits in the same gap may still require conflict resolution.

When a builder starts using a batch field, update `BATCH_READS` and test the projection in the same PR. Keep new diagnostics in `data/snowrecon_runs/<run>.json` with a closed privacy schema. The existing top-level batch keys are frozen. Register new generated reports in `PRODUCTS`. Preserve evidence checks and regenerate from reviewed sources when a consumed field changes.

### Replay and freshness

Each regional command validates the batch input stamps before retaining the other region’s evidence. Without `--prepare`, Hokkaido rebuilds routes, lifts, overlays and the CSV from cached whole lots. For stale shared inputs, run `python3 scripts/snowrecon_batch.py --region japan --prepare` to rebuild both regions. Run the merge and guard checks below afterwards.

### Forest evidence and inputs

Use `verify via registry` for all three prefectures. No open polygon layer inspected established prefectural absence. [Iwate’s planning polygons](https://www.geospatial.jp/ckan/dataset/shp_kitakamijoryu) contain management keys, [Akita’s public service](https://ckan.pref.akita.lg.jp/dataset/050008_forest_001) exposes stand attributes for [鳥海町](https://www.arcgis.com/home/item.html?id=e4a4b1a2c8694dc190315fed24dada85) and [鷹巣町](https://www.arcgis.com/home/item.html?id=34c873f0a48949e393ace46fb440eaba), and [Nagano’s 北信 planning polygons](https://www.geospatial.jp/ckan/dataset/shp-2026-9) describe compartments and operations. None supplies a usable public ownership class.

Run `python3 scripts/snowrecon_batch.py --region honshu --leads HON-003,HON-027 --scan tohoku-resorts` for the stamped result. Add `--prepare` to fetch pinned MOJ XML in memory and recompute. Set `SNOWRECON_HONSHU_BATCH_CACHE` (default `/tmp/hon62`) to the MLIT input directory. Use N03-20260101 prefecture archives named N03_XX.zip, A10/11/12/13/15-15, A09-18 and A29-19 archives with their original _XX_GML.zip names, and [Geofabrik 2026-12-26](https://download.geofabrik.de/asia/japan/tohoku/tohoku-261226.osm.pbf) as tohoku.pbf. W01-14 and W09-05 can use the Run 41 land-use cache. The #82 seed cache is separate. No Chubu road extract is read when the Nagano corridor has no lots.

## 1. TL;DR

A single-page web app for hunting **undervalued land**, with a heavy focus on
**Thai land that is nominee-held and sold by/through foreigners** — the thesis being
that a legally-exposed, motivated (often foreign) seller gives a buyer leverage to
acquire well below ask. The app aggregates ~25k land listings across 20 countries
(Thailand is the priority), scores each for value / forced-sale distress / ownership
leverage, and provides deal-tracking, land-assembly ("package") math, and an
offer-approval workflow shared across devices.

The owner is a foreign (non-Thai) buyer. Anything involving Thai land ownership must
respect that a foreigner **cannot** hold Thai land in their own name (see **§9**).

## 2. Where everything lives

- **Repo:** `github.com/Horizon88/land-app` (moved here from `Horizon88/hello`, which keeps the old history)
- **Branch:** `main`
- **The app:** `docs/index.html` — one ~200 KB vanilla-JS file (Leaflet map +
  filterable table + localStorage workspaces). No build step, no framework.
- **The data:** `docs/shards/` — the entire inventory, one JSON array per country
  (`<country>.<sha256>.json`, numbered parts past 25,000 rows or 25 MiB),
  indexed by `docs/shards/manifest.json`. Read and write it with `scripts/shards.py`
  (`shards.load()` / `shards.save(rows)`, or `shards.read_json(PATH)` /
  `shards.write_json(PATH, rows)` with the old `docs/listings.json` path). `docs/listings.json`
  is a gitignored local copy. Never stage it. Thai daily materializes it at startup,
  checks the published shards after every step and rebuilds Top Picks on recovery.
  Stop before staging if verification fails. Use the manifest for paths.
  Writers publish new content-addressed files before switching the manifest.
  Every save (including partial country updates) regenerates the ≤2 MB
  `views.snowrecon` entry and `docs/shards/snowrecon.<sha256>.json` from
  country rows whose `rb` starts with `src:snowrecon`. This duplicate subset
  is excluded from inventory totals and the legacy copy. Run
  `python3 scripts/snowrecon_guard.py consistent` to verify the rows and hash.
  The view must match the canonical row encoding in manifest order, including
  row count, bytes, SHA-256 and content-addressed path. Sources are informational
  country names. Older hashed source paths do not invalidate matching content.
  External hourly writers (including lightweight view-land and price-watch)
  must run `python3 scripts/shards.py rebuild-view` before staging and committing
  `docs/shards/`. It locks the store and skips unchanged files.
  Use `python3 scripts/snowrecon_guard.py consistent --repair` for view-only
  drift. Fix stale rows or planner evidence at their source first.
  Immediately before merging any SnowRecon PR, run
  `bash scripts/snowrecon_premerge.sh` on the clean PR branch. It merges
  origin/main, rebuilds the view, checks rows and evidence, then commits any
  view changes. Resolve conflicts and rerun if needed. Push the checked head
  and repeat if main advances. Use `--dry-run` for read-only local checks.
  Direct Plot Swipe links load only this listing view, falling back to Japan
  and USA for older manifests or a view digest mismatch. Leaving Swipe replaces it with country rows.
  Run `python3 scripts/migrate_to_shards.py` once on a clean main checkout to
  verify and stage the migration. Keep the original Git commit available on retries.
  `docs/top_picks.json` (committed, ≤5,000 rows) is the app's first paint.
- **Overpass cache.** The shared `snowrecon_core.overpass` cache in `/tmp/sr-context/overpass`
  records fetch time and expires after seven days. Set `max_age` in seconds
  or use `max_age=None` to pin a cached response, including an undated legacy file.
- **SnowRecon Run 5, Backup A (December 24, 2026).** Run 10 supersedes this hold.
  The Japan bonus run stopped at its OSM gate. Overpass and the Geofabrik
  Hokkaido extract had no matching `leisure=ski_resort` anchors. Niseko United
  (relation 14756845), Furano (way 598421263) and Rusutsu (way 1081650975)
  use `landuse=winter_sports`. Yōtei (node 204683948) is `natural=volcano`.
  Run 5 rejected these candidates. Run 10 checks the IDs and tags above.
  [A13 v3.2](https://nlftp.mlit.go.jp/ksj/gml/product_spec/KS-PS-A13-v3_2.pdf)
  has no distinct prefectural category. The existing forest inputs are
  [Hokkaido](https://nlftp.mlit.go.jp/ksj/gml/data/A13/A13-15/A13-15_01_GML.zip)
  and [Iwate](https://nlftp.mlit.go.jp/ksj/gml/data/A13/A13-15/A13-15_03_GML.zip).

  **Run 8 overlay shards.** The planner and card read `docs/snowrecon_routes.json`
  for feasibility, distance, maximum grade and round-trip metrics. A vehicle tap
  loads `docs/snowrecon_routes/<id>.json` once for both paths (lon, lat).
  Missing files are cached as empty. Other failures retry on the next tap.
  To regenerate the route summary and paths after
  updating outlines or road context, install the repo requirements plus
  `osmium==4.4.0`. Set `SNOWRECON_ROUTE_CACHE` outside the checkout (default
  `/tmp/sr5-routes`). Under its `osm/` directory save the December 23
  [Geofabrik](https://download.geofabrik.de/) extracts as `<region>.osm.pbf`
  for asia/japan/{hokkaido,tohoku} and north-america/us/{montana,idaho,oregon,nevada}.
  Run `python3 scripts/snowrecon_routes.py`, then the polygon, privacy and browser
  checks. Keep extracts and DEM tiles local.

  **Run 26 road distances.** With current outlines, context and vehicle
  summaries, run `python3 scripts/snowrecon_routes.py --roads-only` then
  `python3 scripts/snowrecon_merge.py`. The first command reads cached OSM
  extracts and leaves DEM routing and path shards alone. If route inputs
  changed, run the full route builder instead. If the route summary changes,
  rebuild T-bars before merging and run `python3 scripts/check_snowrecon_fresh.py`.

  Each summary's `road` records the start [longitude, latitude], highway
  class, rounded metres to the outline and basis. The gate keeps context
  distances, including labelled tracks. Only missing distances use the
  route start. New OSM starts exclude tracks and show “route start” on
  the card. OR/ID and Ruby join these fields in `snowFacts` because they
  load directly from V2. Mapped proximity does not establish legal access
  or winter maintenance. No scores or ranks are recalculated.

  For gaps and track starts, use the closest eligible OSM road to the outline
  within 12 km under the context access filter. Snap to a GSI DEM10B z14
  (Japan) or Terrarium z13 (US) cell. Search the rectangle from road to highest
  in-outline cell plus 500 m per side. Dijkstra minimizes horizontal distance
  over eight neighbours with absolute step angles ≤25° (cat) or ≤15° (tracked
  side-by-side). Efficiency is positive net rise divided by twice the one-way
  distance in km. Null means unverified. A failed search applies only to that
  window. The grid ignores turning radius, side slope, obstacles, crossings,
  property boundaries, legal access and snow conditions. These are terrain
  estimates only. Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
- **Open the live app.** GitHub Pages is off (`https://horizon88.github.io/land-app/`
  returns 404). The page Edmund opens is the githack build of `docs/` on `main`:
  `https://raw.githack.com/Horizon88/land-app/main/docs/index.html`
  Plot Swipe for the SnowRecon deck is that URL plus `#snowrecon` (Japan only).
  Montana is `#snowrecon-us`. The 11-card Clearable deck is `#snowrecon-clear`. North of 44°N is
  `#snowrecon-north44` and the multi-parcel assemblies are `#snowrecon-multiparcel`.
  Rankoshi is `#snowrecon-rankoshi`, Furano is `#snowrecon-furano`. Cards open on a live
  Leaflet map (`docs/snowrecon_map.js`, polygons in `docs/snowrecon_plots.geojson`);
  The committed bundle includes the plots, parcel overlay and per-plot
  neighbor lines. Run `python scripts/snowrecon_legacy.py` to refresh the
  27 legacy point lookups from Montana State Library cadastral layer 1 and
  MOJ AMX April 2024 z14. The snapshot in `data/snowrecon_legacy.json`
  contains only hit counts and geometry for unique hits. Run the polygon
  generator with the original four scans after refreshing. The legacy pass
  uses strict interior containment and ±10% of listed square meters, before
  and after rounding. It never substitutes clipped neighbor linework for
  the full parcel. Check the bundle with the polygon and privacy checkers,
  Python and Node tests, and the browser check before publishing.
  The December 23 lookup promoted NT1-12, PF-012, PF-221, W1-03, W5-07
  and W7-02. PF-234, PF-241 and PF-243 each had two containing lots.
  The other 18 markers had one undersized parcel. Shortfalls as a percentage
  of listed area, rounded to two decimals, were as follows.

  | Unit | Shortfall | Unit | Shortfall |
  |---|---:|---|---:|
  | MT-U03 | 53.35% | MT-U04 | 69.44% |
  | MT-U05 | 33.73% | MT-U12 | 77.92% |
  | MT-U14 | 87.58% | MT-U15 | 70.70% |
  | MT-U16 | 54.83% | MT-U17 | 52.60% |
  | MT-U18 | 37.01% | MT-U20 | 91.48% |
  | MT-U21 | 12.32% | MT-U23 | 55.30% |
  | MT-U24 | 58.02% | MT-U25 | 62.49% |
  | MT-U27 | 88.68% | MT-U28 | 87.41% |
  | MT-U29 | 50.21% | NT2-05v | 43.30% |

  Steepness starts on and uses Mapzen Terrarium elevations. The overlay fades
  in above 18°, reaching yellow at 23°, orange at 29°, red at 35° and purple
  at 45° and above. The legend follows the same stops. This display scale
  leaves the sustained >35° warning and all terrain calculations unchanged.
  Slides retains archived slope images with their own embedded keys.
  Lines starts off. Its first click fetches `docs/snowrecon_terrain/<id>.geojson`
  and draws the active plot above parcel paths and below pins. Lines stays on
  across swipes and prefetches the next open card while enabled. Plots without
  features have no shard. The map skips rows marked `has_lines: false`.
  Each shard is capped at 250,000 bytes. Terrain and route folders are capped at
  14,000,000 and 3,500,000 bytes respectively. Four terrain collections exceed
  the file cap as compact JSON (HR1-01, HR4-02, ORID-022 and PF-215). They use
  gzip at the same URL. Decode the gzip signature with `read_terrain` in
  `scripts/snowrecon_shard.py` or the map’s DecompressionStream before parsing.
  To replay the original migration without DEM work, run
  `python scripts/snowrecon_shard.py 295551f0` in a disposable checkout.
  This replaces both overlay sets and checks byte-for-byte reconstruction
  against the three original files from Git.
  Purple marks continuous >35° fall lines of at least 100 horizontal metres.
  Green marks the edge-connected 15–25° patch with the greatest vertical span.
  The card reports the whole plot’s band shares and that patch’s vertical metres.
  These are terrain estimates. A connected patch does not establish a skiable route.
  Keep the display separate from v2 scoring, which uses different model inputs.

  After updating outlines, run `python scripts/snowrecon_terrain.py` with the
  dependencies in `requirements.txt`. It reads the public polygons, samples
  pixel centres, computes slopes by central differences and traces the steepest
  descending neighbour of eight until the grade or plot ends. Band limits are
  [15,25), [25,35] and >35°. The map shapes are simplified and clipped after
  measurement. US plots use AWS Terrarium z15. Japan uses GSI DEM5A z15 with
  bilinear DEM10B z14 gap fill, so the Terrarium shading can differ in Japan.
  Missing elevations after fallback give a null row and no shapes. Commit
  `data/snowrecon_terrain.json`, the card copy in `docs/` (adds
  `has_lines` and `has_tbar` to measured rows) and the shards, without tile caches. The December 24 build measured all 298 outlines,
  including 65 with sustained runs. Marker-only cards say “terrain unverified”.

- **SnowRecon Run 37 · Map layers.** The Layers sheet and live key use
  `LAYERS` in `docs/snowrecon_map.js`. Add a stable key, label, group
  (`base`, `terrain`, `access`, `lifts` or `context`), an `available(row)` check
  against the plot and its terrain/route summaries, and a `legend` array of
  `{swatch:STYLE.example, text}`. Use that same style for drawing. The
  `bind(target,id,ctx)` factory returns a function taking an on/off boolean.
  Load shards lazily with `overlay()`, discard late results after unmount or
  switch-off, and call `ctx.failed()` on failure. Add the key to
  `presets.planner` only if it belongs in Planner view.
  The device-only `snowrecon_layers_v1` holds the base, preset, overlays and
  last custom selection. Defaults are Satellite and Steepness. Clean keeps
  boundaries. Unavailable layers stay selected for later cards. A link like
  `#snowrecon-rankoshi?layers=lines,route,tbar` replaces the overlay list
  until an explicit edit. It leaves notes, pins and Sync alone. Set
  `SNOW_SCREENSHOTS` to an existing directory to capture mobile evidence
  with `node scripts/check_snowrecon_browser.cjs`.
- **SnowRecon Run 14 · T-bar alignment.** After rebuilding plots, terrain,
  context, routes and v2, run `python3 scripts/snowrecon_tbar.py` then
  `python3 scripts/snowrecon_merge.py`. The first uses the terrain DEM loader
  above and writes `data/snowrecon_tbar.json` plus one GeoJSON Feature in
  `docs/snowrecon_tbar/` per passing plot. The merge publishes planner rows
  by ID in `docs/snowrecon_tbar.json` (including western cards) and updates
  the terrain flags. Keep DEM caches local. Run the polygon, privacy and
  freshness checks. Route shard contents affect access distance and tie breaks.
  Changes to v2, decks, terrain or context require refreshing regional snow lines and the screen before merge.

  The planner checks pairs on a centred 20 m grid inside a 10 m inset,
  coarsening to at most 400 points. An entire straight 10 m radius corridor
  must fit inside the outline. Require 300–1,200 horizontal metres, at least
  80 m rise and 8–27° mean grade. Sample at equal intervals of at most 30 m
  including both ends. Reject descents, pitches above 30° and cross-slopes
  above 8° measured between the two corridor edges. Bilinear DEM samples
  supply the heights. Choose greatest rise, then shortest distance from the
  bottom to the cat-route endpoint or, failing that, the lot-side road point.
  GeoJSON endpoints include elevation so offline checks can verify mean grade.

  The solid white T-bar with end ticks and dashed Honshu OSM lifts toggle
  independently. No shard means no passing pair or missing DEM coverage.
  Only an unknown result falls back to the original lift flag in the checklist.
  This discrete terrain screen cannot establish engineering feasibility,
  ownership or access. Some Honshu outlines are OSM footprints. Keep these
  results separate from model scores and ranks.

  Each card fetches one simplified MultiLineString collection from
  `docs/snowrecon_neighbors/<plot>.geojson`. The December 2026 build used MOJ
  AMX April 2024 z14 fude tiles and Montana DNRC DNRALL/Cadastral FeatureServer
  layer 0. Clip boundary lines to 1.3 km around the plot, dissolve shared edges
  by status and simplify at 0.000012°. Keep only coordinates and a boolean forest
  flag. Coral indicates a Japanese parcel interior point within MLIT A13 (2015)
  layers 08 or 10. This screen can miss partial overlap. Montana has no mask.
  White does not establish private ownership or clearing eligibility.
  Slides keeps the photo carousel. Map comment pins and per-plot notes live in
  localStorage (`snowrecon_map_notes_v1`, scoped by Sync database and room) and ride
  the Sync room under `/snowMapNotes`. Slide-pin notes from the other Plot Swipe notes
  format stay on their own key and path.
  Commit-pin with
  `https://rawcdn.githack.com/Horizon88/land-app/<sha>/docs/index.html#snowrecon`
  when the branch URL is still serving a cached copy.
- **There is no login.** It's a static page. The only "account" feature is a Firebase
  **☁ Sync** pairing (a code, not a password) so a second person (the owner's
  partner, "Siri") can approve offers and have them reach the owner across devices.

### Key files
| Path | What it is |
|---|---|
| `docs/index.html` | the whole app (UI, filters, scoring display, deal tracking, offer drafts) |
| `docs/shards/*.json` + `manifest.json` | full listing inventory, per country (rows as in §4) |
| `docs/top_picks.json` | first-paint preview: every Top Pick + strong rows, ≤5,000 |
| `docs/saved_plots.json` | manually-saved DOL parcels incl. the live Khao Thong target |
| `docs/foreign_notes.json` | per-country foreign-ownership notes (sidecar) |
| `docs/plans/*.html` | standalone deliverables (site layouts, DD letter) |
| `scripts/*_scrape.py` / `*_merge.py` | per-source scraper → merge pipeline (§6) |
| `scripts/nominee_scan.py` / `nominee_merge.py` | Thai nominee/leverage scoring (§5) |
| `scripts/clean_listings.py` | data-quality + value-flag pass, run last (§6) |
| `browser_ext/` | MV3 extension to capture auth-walled sites (FB, BAM, DOL) |

## 3. The strategy (why the scores exist)

The owner wants **leverage against a forced seller**, not just a cheap price. Three
independent signals, each its own field and filter:

1. **Ownership leverage (Thai only).** Thai land held in a company where the *only*
   exit offered is a **share transfer** ("Company"-only ownership on FazWaz) is a
   strong signal the land is **nominee-structured** — technically illegal under the
   Land Code, so the seller is exposed and motivated. Scored in `leverage`.
2. **Forced-sale distress.** Keyword + age signals: "urgent / must sell / price
   reduced / relocation / divorce", plus long time-on-market. Scored in `distress`.
3. **Value.** Underpriced $/m² vs. its own region (bottom quartile). Boolean
   `distressed` (yes, badly named — see §8).

Title quality matters: **Chanote (Nor Sor 4 Jor)** freehold > NS3G > NS3 > leasehold.
Leaseholds are largely excluded from leverage (a 30+30+30 "90-year lease" is deemed
invalid by the Thai Supreme Court, so it's not a real asset).

## 4. Data model — `docs/listings.json`

One flat JSON array. Rows are terse (keys abbreviated to keep the payload small).
Common fields:

| key | meaning |
|---|---|
| `tp` | type, always `"land"` |
| `cf` | country (e.g. `"Thailand"`) |
| `rg` | region/province (⚠ spelling varies by source — `"Phangnga"` (DotProperty) vs `"Phang Nga"` (FazWaz) are the same province) |
| `a` | area/locality label |
| `ac` / `m2` | size in acres / square metres |
| `usd` | price in USD (converted; THB source ≈ /36) |
| `upm` | USD per m² (the value metric) |
| `cur` / `lp` | original currency + list price string |
| `v` | view (`sea_view`, `sea_visible`, `coastal`, …) |
| `t` | title type (`Chanote`, `NS3`, …) |
| `lat` / `lon` | coords (5-dp ≈ 1 m) |
| `r` | overall rating/score (sort default) |
| `rb` | score breakdown string, starts with `src:<source>` |
| `u` | source URL (unique key) |
| `imgs` | image URLs |
| `days_on_market` / `first_seen` | staleness |
| `distress` (int) / `distress_breakdown` | 🔥 forced-sale score + why |
| `distressed` (bool) | 💎 bottom-quartile-$/m² value flag (§8) |
| `leverage` (int) / `nominee` | 🎯 Thai ownership-leverage score + evidence |
| `t`, `th_title_bonus` | Thai title quality |
| `coast_km` / `ski_km` | distance to coast / ski lift |
| `price_is_official` | true for DOL parcels priced at treasury value (suppresses bid guidance) |
| `has_market_ask` / `xref_url` | a DOL parcel cross-referenced to a real market listing |

## 5. Scoring models (in the scripts + app)

- **`leverage`** (nominee_merge.py): `n` (nominee signal from FazWaz "Land Ownership"
  field — `Company`-only = +45) + `e` (exit-pressure keywords) + staleness bonus +
  title-quality bonus. 224 Thai rows currently flagged, ~63 with active exit pressure.
- **`distress`** (each merge script): keyword hits + time-on-market tiers. ≥30 = the
  🔥 "Forced-sale signals" filter. 205 Thai rows.
- **`distressed`** (clean_listings.py): true when `upm` is in the bottom quartile of a
  ≥8-comp same-country/region cohort. 876 Thai rows. The 💎 "Cheap for area" filter.
- **`fairValue(r)`** (in index.html): fair value = median $/m² of **size-similar AND
  view-matched** comps (sea-view compared only to sea-view, never blended with inland)
  × parcel size × title multiplier. Opening bid = fair − a discount widened by
  leverage / distress / staleness, capped below ask. This is the "what should I offer"
  engine shown in each listing's detail panel.

## 6. Refresh — how to pull new listings

### Daily refresh and SnowRecon

A rebased manifest can still select a shard built before a SnowRecon change.
After each successful rebase, the daily job rebuilds the rows, verifies the
saved inventory and privacy checks, then runs `python3 scripts/snowrecon_guard.py consistent`.
Every plot must match the committed inputs, allowing daily enrichment and
coordinate rounding. The guard also checks the snowline and public-land
planner rows. The job amends changed outputs and retries a rejected push
once from the latest branch tip. A rebase or validation failure stops publication.

If main fails, start a repair branch from current main. Run the guard to
identify stale IDs and fields, run `python3 scripts/snowrecon_merge.py`, then
rerun `consistent` and `python3 scripts/check_snowrecon_privacy.py`. For stale
public-land planner data, regenerate the western metrics first (see below).
Review and commit the regenerated shard files, manifest and changed summaries
together in a repair PR.


Pipeline per Thai source is **scrape → merge**, then global **nominee scan → nominee
merge → clean**. The daily run is `python3 scripts/th_daily.py` (see `scripts/th_daily_task.md`).
Known limit: the row-loss guard is source-wide only (no merge below 80% of held rows), so a province
that vanishes within that margin merges as delisted; a FazWaz-south region whose URLs all 404 is a report note, not a block.

How each Thai source is fetched (as of 2026-12-11; the old "relay GET the HTML" path is dead):

- **PropertyHub** — `POST https://api.propertyhub.in.th/graphql`. The province HTML is behind
  Bunny Shield; direct curl and the relay (including `render=1`) only get the challenge page.
- **FazWaz** — datacenter IPs get a Cloudflare challenge on the HTML, `/graphql` and the sitemap.
  `scripts/fazwaz_south_th_scrape.py` uses the relay's headless browser
  (`https://landrelay.flag-theory.workers.dev/?render=1&wait=5000&url=...`) and reads JSON-LD.
  That burns the ~10 min/day render budget; keep it to list pages.
- **BAM** — `POST https://bam-bo-api-prd.bam.co.th/api/v3/properties/search/list` with
  `{"page", "pageSize": 50, "assetType": "land"|"commercial"|"condominium"}`. No browser.

The Cloudflare Worker relay is still
`https://landrelay.flag-theory.workers.dev/?url=<encoded>` for other scrapers; add `&render=1&wait=N`
for JS pages, but that burns a ~10 min/day browser-rendering budget — avoid unless
needed. From repo root:

```bash
# 1. clear caches for a genuine fresh fetch, snapshot current URLs to diff
rm -f /tmp/dotproperty.json /tmp/fazwaz_south.json /tmp/propertyhub_th.json
before_urls=$(mktemp)
python3 -c "import json; from scripts import shards; print(json.dumps([r['u'] for r in shards.load()]))" > "$before_urls"

# 2. scrape (each takes a few min; can run in parallel)
python3 scripts/dotproperty_scrape.py       # 10 South-Thai provinces, list-page JSON-LD
python3 scripts/fazwaz_south_th_scrape.py    # coastal provinces, detail pages, distress
python3 scripts/propertyhub_th_scrape.py     # Thai-language portal

# 3. merge (order matters; dotproperty dedups against FazWaz syndication)
python3 scripts/fazwaz_south_th_merge.py
python3 scripts/propertyhub_th_merge.py
python3 scripts/dotproperty_merge.py

# 4. re-score Thai nominee/leverage (only scans new FazWaz pages; resumes from cache)
python3 scripts/nominee_scan.py && python3 scripts/nominee_merge.py

# 5. ALWAYS run last: data-quality + value-flag pass
python3 scripts/clean_listings.py

# 6. commit + push to the working branch
git add docs/ && git commit -m "Refresh Thai inventory" && git push origin main
```

### 6b. SnowRecon winners (ski-terrain plots)

**Runs 13, 23 and 25 regional snow lines.** Base floor is a display and checklist
criterion. The McCall-last sort still uses the original Idaho V2 rule.
The merger publishes a compact sidecar for all cards, including the legacy
winners without mapped polygons and western rows loaded outside the listing
shards. No scoring inputs change.

* Assign the named decks to their regions, keeping the three OR/ID ranges
  separate. For mixed Hokkaido cards use the closest Rankoshi, Furano or
  north44 deck point within 60 km, otherwise leave the region unknown.
  Include every eligible station within 60 km of any card in that group.
  Distance and deck membership are proxies for range membership. There is
  no ridgeline mask. Tohoku covers the full Honshu scan including Nagano.
* US observations are SNOTEL daily SNWD. The December 2026 build used
  [NOAA GHCN-Daily](https://www.ncei.noaa.gov/pub/data/ghcn/daily/readme.txt)
  USS stations because NRCS AWDB timed out. Use depths with blank QFLAG in mm,
  converted to cm, for stations reporting in the season ending June 2026.
  Average counts of days at or above 50 cm over each station's latest ten
  complete July–June seasons. Years are ending years. Skip incomplete
  seasons without filling gaps. The optional [AWDB](https://wcc.sc.egov.usda.gov/awdbRestApi/)
  daily path reads the scan's cache/snotel first and converts inches to cm.
  Run 23 verifies every Montana and Wallowas USS series against NRCS AWDB
  `networkCode=SNTL` and a `:SNTL` triplet. Require a unique same-state
  site within 1.5 km because the NOAA coordinates are rounded. No COOP.
  Montana groups are connected components of plots linked at ≤60 km,
  labeled by least plot ID. The 60 km station radius applies within each
  group. MT-O07 and MT-O08 qualify. MT-O09 and MT-O10 fall below r² 0.4,
  and Wallowas has five stations. All three retain null station floors.
  McCall, Baker / Elkhorns, Ruby and Iwate retain the Run 25 records.
* Match [JMA AMeDAS](https://www.jma.go.jp/bosai/amedas/const/amedastable.json)
  snow stations by name and coordinates to [JMA normals](https://www.data.jma.go.jp/stats/etrn/).
  Use the annual count under 最深積雪 ≧50cm and its published period, which
  may be shorter than 1991–2020. Omit missing day counts. These normals and
  recent US observations describe different periods.
* Fit days against elevation (or mesh depth below) by ordinary least squares. Require six stations,
  positive slope and r² ≥ 0.4. McCall predicts D* = 113.239 days at
  score.cfg["floor_m"]["ID"] = 1,700 m. Solve (D* − intercept) / slope.
  Treat D* as fixed. Divide the fitted mean's standard error at that crossing
  by the slope to get metres or centimetres. This band excludes anchor uncertainty and
  variation among individual plots. Iwate's crossing exceeds the highest
  station, so it is an extrapolation. If McCall fails, show only the lowest
  station with median seasonal maximum ≥100 cm (JMA normal maximum in Japan).
* Run 23 uses [MLIT G02-12 平年値メッシュ](https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-G02.html),
  JMA 1981–2010 normals, field G02_058 (annual 最深積雪, cm). The free
  fallback predates the usual station period by ten years. Sample the
  JIS X 0410 third-order cell at each AMeDAS site and at the lowest
  in-outline DEM point, never the pin. Regress station days on mesh cm.
  Compare the plot cell with the unrounded crossing ± one SE. The mesh
  says nothing about elevation in metres, so leave floor_m and se_m null.
  Shiribeshi needs 155.81 ± 3.60 cm, Kamikawa 142.01 ± 5.20,
  North44 147.41 ± 4.32 and Tohoku 229.40 ± 5.22. No base cell means
  unknown. If a grid fit fails or has no samples, only a station within
  15 km at or below base with ≥D* observed days can establish a pass.
  No qualifying local station leaves the result unknown.
* **Runs 52–53, regional lift-base check (26 December 2026).** Run
  `python3 scripts/snowrecon_floor_check.py` after changes to the snow-line
  evidence. It writes the detailed `data/snowrecon_floor_check.json` and a
  numeric/boolean regional summary for Plot Swipe in `docs/snowrecon_floor_check.json`.
  The Snow section reads the summary only for display. Leave plot verdicts,
  checks, presets, verified counts, scores and ranks unchanged.
  * Search within 30 km of any regional plot in Shiribeshi, Kamikawa,
    North44, Iwate and Tohoku to keep Japan's dense ski networks local.
    Use 60 km in McCall, Baker / Elkhorns, Wallowas, Ruby and Montana
    MT-O07 through MT-O10 to cover sparser western areas at the SNOTEL
    search scale. A polygon can contribute once in each overlapping region.
  * [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)
    (ODbL), via Overpass. Count a winter_sports polygon with an active
    chair, gondola, drag, T-bar, platter or mixed lift endpoint. Exclude
    inactive lifecycle tags and inter-area transfer lifts. OSM status is
    a proxy for operations. Split polygons, stale tags, access gondolas,
    snowmaking and limited seasons can all affect this comparison. Refresh
    the Overpass snapshot by moving the JSON cache out of
    `/tmp/sr-context/floor`. DEM tiles stay there for reuse.
  * Sample both endpoints with GSI DEM10 or US Terrarium. Use the lowest
    base and highest summit across qualifying lifts. Apply the existing
    unrounded ±1 SE bands to G02 depth or elevation, as published.
    Iwate still uses 903 ± 162 m. Its separate experimental G02 fit on
    18 stations gives 258.74 ± 17.32 cm and fails 10 of 11 bases as well.
    MT-O09, MT-O10 and Wallowas are reference only. For Run 34, report
    snow days at the closest regional SNOTEL at or below the base, null
    if none qualifies.
  * Flag `floor_suspect` when at least half of a nonempty sample fails.
    Kamikawa, North44, Iwate, Tohoku, McCall, Ruby, MT-O07 and MT-O08
    trigger review. Shiribeshi and Baker / Elkhorns do not. Ruby has just
    one mapped reference, Elko Snobowl (1,930 m), about 504 m below the
    crossing. It cannot establish a reliable Ruby Mountains floor.
  * The alternative uses the regional 25th percentile in metres and its
    bootstrap SE (10,000 resamples, seed 5253). One observation gives
    zero bootstrap spread and no evidence about between-area variability.
    Compare against existing plot elevations, including recorded route
    proxies. Count any pass/marginal/fail change, omitting unknowns.
    The scenario changes 153 of 222 comparable labels, including 41 of
    66 US labels (62 fail and four marginal today). No changes are applied.

| Area and operator source | Operator base | DEM base | Difference |
|---|---:|---:|---:|
| [Furano](https://www.princehotels.com/en/ski/furano/) | 235 m | 236 m | +1 m |
| [Naeba](https://www.princehotels.com/en/ski/naeba/) | 900 m | 880 m | −20 m |
| [Shiga Kogen Yakebitaiyama](https://www.princehotels.com/en/ski/shiga_kogen/) | 1,555 m | 1,553 m | −2 m |
| [Turner Mountain](https://www.skiturner.com/) | 3,842 ft (1,171 m) | 1,179 m | +8 m |
| [Whitefish](https://skiwhitefish.com/mountain-stats/) | 4,464 ft (1,361 m) | 1,367 m | +7 m |
| [Discovery](https://www.skidiscovery.com/the-mountain/) | 8,158 ft summit − 2,388 ft vertical (1,759 m) | 1,743 m | −15 m |

Differences use unrounded elevations and 0.3048 m/ft. Discovery's lowest elevation is inferred from the operator's summit and vertical drop. All six checks are within 30 m.

* The stamped input `data/snowrecon_mesh.json` holds sampled depths,
  station and screen cells, nearby station IDs and per-tile SHA-256.
  Fetch `G02-12_{tile}-jgd_GML.zip` under
  [G02-12](https://nlftp.mlit.go.jp/ksj/gml/data/G02/G02-12/) using
  the first four digits of the cell. Never commit archives. On a refresh,
  compute codes with `mesh_code(lat, lon)` from AMeDAS degrees/minutes
  and Run 25 base_pt or the screen's terrain.minimum. Update `within_15km`
  with `local_ids` on those bases and the station inventory. Pin archive
  hashes and use `load_mesh` to extract the union of sampled cells.
  Set `SNOWRECON_VERIFY_MESH=1` for both builders to replay raw extraction,
  validate checksums and verify the base samples and nearby IDs.
* Run 25 chooses the v2 route low (`v2_low`, including direct western rows),
  then the card's `base_m` (`row_base`), then terrain `base_m` (`dem_min`).
  Terrain base and top are the minimum and maximum pixel-centre samples
  inside the published outline, rounded independently to metres. Their
  difference can differ from rounded relief by 1 m. Reuse `base_pt` for
  mesh sampling. It gives the minimum cell centre as [longitude, latitude]
  at five decimals. If rounding crosses the boundary, use the closest
  interior five-decimal point in that cell.
* For a missing base in a region with a qualifying floor, sample the route
  DEM at the existing context `lot_pt` if available. This is an unverified
  access-point proxy (`route_point`, `route_m`), never an outline minimum.
  NT2-05v has no verified outline. Its legacy point is about 2.4 km from the
  listing marker. Treat its verdict as provisional. Other marker-only plots
  currently lack qualifying floors and keep null bases and verdicts.
* Compare the selected elevation with the unrounded floor ± one SE. At or above the
  upper bound passes, below the lower bound fails. Marginal and missing
  results are unknown for filtering. No plot base is inferred from relief.
  Run 23 has 34 passes, 178 failures, 10 marginal and 133 unknowns.

#### Floor v1 vs v2

Runs 56 and 35 keep the Idaho D* verdict in `floor_verdict`. The planner
also reads `floor_verdict_v2`. Both appear in the verdict strip and Snow
section. The checklist, filters, sort by checks and six-gate badges share
one active floor check. Scores, deck ranks, screen promotions and the
McCall deferral stay unchanged.

* Use #112's active lift inventory. A major ski area needs ≥3 active lifts
  and ≥300 m between its lowest and highest lift endpoints. Count each
  qualifying area once per region. Only `floor_suspect` regions with
  `n_major >= 6` qualify. Kamikawa (6) and Tohoku (92) qualify. North44
  (3), Iwate (5) and unflagged Shiribeshi (8) keep v1. The fallback label
  is “v1 (insufficient operator reference)”. Reference-only areas stay
  unknown. Iwate's experimental mesh is excluded.
* Take the median major base in the original units, G02 cm in mesh regions
  and DEM metres elsewhere. A cat operation cannot assume snowmaking, so
  the lower quartile is only a sensitivity check. Report linear 25th and
  75th percentiles and the sample SD of 10,000 resampled medians (NumPy
  seed 56 per region). Compare unrounded values using the same ±1 SE
  bands as v1. The estimates reflect the mapped sample, including biases
  from snowmaking, overlapping regions and incomplete OSM coverage.
* For Run 35 fit G02 depth against GSI DEM elevation (z12 cell-centre
  samples) across the 5×5 window centred on the outline minimum's mesh
  cell. Invert the slope separately for each threshold. Require ≥3 valid
  pairs and positive slope. Suppress crossings below sea level or more
  than one local elevation range beyond the sample. Crossings outside
  the sampled heights are extrapolations. Elevation regions use the
  crossing directly. A missing estimate is unknown, never zero vertical.
* Replay #77's edge-connected 15–25° return component with the largest
  vertical span. Its actual minimum is `ski_base_m`. Vertical is the
  positive part of pod top minus the higher of pod bottom and snowline.
  These diagnostics never feed the floor check. Set
  `SNOWRECON_REFRESH_LOCAL=1` on the snowline command to regenerate
  `data/snowrecon_local.json` from pinned G02, DEM and terrain inputs.
  Regular rebuilds replay those numeric samples offline. The audit, screen
  and belt hash the v1 projection to avoid a feedback loop. Snowline
  hashes the full audit and local sample, and merge hashes all evidence.
* Default `SNOWRECON_FLOOR_POLICY` is `v1`. “Floor policy preview: v2”
  saves only `snowrecon_floor_preview_v2` on this device. FN-01 adds one
  Furano badge under v2. See Run 59 below for regional adoption.
* Run 34 two-anchor comparison is **GO** for follow-up. Run 18 remains
  **DEFER**. Neither changes the active policy in this release.

### Run 59 · Opportunity grid and regional floors

The shipped policy keeps v1 everywhere. The optional `regions` object in
`scripts/snowrecon_policy.json` overrides `SNOWRECON_FLOOR_POLICY` by exact
region name. Mirror it in `floorRegions` in `docs/index.html`. Only eligible
regions may resolve to v2. Run the builder and checks below after a change.
The preview checkbox and map selector share the device's v2 preview setting.
Explicit v1 is temporary. Active restores the configured regional floors.
These controls change the planner checks and map, leaving scores and outlines alone.

Run from the repo root with the #81 OSM extract and resort anchors, the #86
N03 and A13 archives, #107 land-use cache, and warm GSI and AMX geometry
caches. The builder needs osmium as in the resort scan. Missing cached DEM
or parcel evidence yields unknown. G02 uses the #95 archive hashes only.
Use `--fetch-mesh` to retrieve missing pinned archives. Missing or invalid
depths remain unavailable even after a fetch.

```sh
python3 scripts/snowrecon_opportunity.py
python3 scripts/snowrecon_scan.py resort_belt --targets data/snowrecon_scan_targets.json --dry-run
python3 scripts/check_snowrecon_polygons.py
python3 scripts/check_snowrecon_privacy.py
python3 scripts/check_snowrecon_fresh.py
```

* Include JIS third-order centres in N03 polygons clipped to the 40 km
  resort buffer, plus the eight full North44 towns in the parcel comparison.
  Exclude Oshima, Hiyama and Iwanai. The offline checker pins the sorted
  mesh, municipality and region tuples from this intersection. Recompute
  and independently review the digest when boundaries or deck seeds change.
* The data snowline fits supply v1. The operator fit supplies v2 only for
  eligible regions. Both use the same ±1 SE rule. With no named deck seed
  within 60 km the verdict is unknown. The 道有林 code table conservatively
  defers listed municipalities even if individual parcels might clear.
* Stage one takes at most 6,000 cells. Look for 150 m of relief using
  cached z14 samples and a one-cell halo for runs that cross a boundary.
  Require an eligible road within 2 km of the cell. Stage two reserves the
  verified bases under both floor scenarios and every published resort-belt
  run endpoint, including markers. Distribute remaining slots across sorted
  surviving mesh codes. Test up to 800 cells and 1,200 unique
  AMX tiles. Look for at least one of 100 sample points with parcel coverage
  outside national or protection forest and screened park or conservation
  restrictions. Verify actual boundaries, contiguous terrain, winter access,
  ownership and permits separately. A missing sample can miss a small parcel.
* The 600,000-byte public file groups identical cell attributes in `cells`.
  Each `codes` array contains eight-digit strings sharing town, region,
  screen and v1/v2/active snow verdicts. Only a pass with an open screen
  contributes to municipality totals. Inconsistencies are verified base mesh
  codes without an active opening. More than 10% stops publication. Every
  published belt base must be present and open, regardless of the six-gate
  threshold. `audited` counts distinct meshes across both cohorts. The
  manifest input tracks the SnowRecon view digest and checks the shard
  bytes so unrelated hourly listing refreshes can proceed.
* Target schema version 2 has `_inputs`, `policy` set to `active`, and
  sorted mesh arrays. All require an active snow pass. The default
  `--open-kind open` requires a sampled opening. Use `limit` for survivors
  deferred by the sampling budget, `unknown` for missing terrain or parcel
  evidence, and `open_except_parcels` for cells passing up to the parcel
  check with absent coverage or missing tiles. A missing parcel tile can
  put a code in both of the latter groups. Comma-separated selectors such
  as `--open-kind open,open_except_parcels` deduplicate the union.
  Run 61 consumers pinning the v1 bytes must review the v2 digest before
  switching. A one-cell halo allows descending runs into target bases.
  Both scan modes check containment using the original municipal mask.
  The scan checks input stamps and selected codes before reading DEM tiles.
  The unfiltered scan retains its existing v1 rules.
* If #114 is available the summary shows municipality and area only.
  It never uses a public sale as a plot or map marker.

### Snowline rebuild

Rebuild with Python 3.9+ and curl. Raw downloads stay in
`~/.cache/snowrecon/snowline` or `$SNOWLINE_CACHE`. The default uses NOAA daily depths and the AWDB station inventory
(cache key `awdb-stations`). Set `SNOWLINE_SOURCE=awdb` and
`SNOWRECON_SCAN` for AWDB daily data in Montana and Wallowas only.

```bash
# For unchanged outlines, preserve overlay shards and refresh metrics only.
# SNOWRECON_DEM_CACHE can point at layer-z-x-y.png files (empty for 404).
# The access-point fallback uses the route builder's SNOWRECON_ROUTE_CACHE.
python3 scripts/snowrecon_terrain.py --metrics-only
python3 scripts/snowrecon_snowline.py
python3 scripts/snowrecon_screen.py
python3 scripts/snowrecon_merge.py
```

Then recheck Honshu inclusion with `snowrecon_honshu.candidates()` before
rebuilding the Honshu deck. A qualifying Tohoku floor overrides the planner
parameter. Otherwise the existing JP model value (100 m offline) precedes
the 800 m fallback. Repeat snowline and merge if the candidate set changes.

**Run 32 resort belt (26 December 2026).** Open `#snowrecon-resort-belt`.
Run 28 had no scanner on the starting revision. The region configuration
in `scripts/snowrecon_scan.py` clips N03-2026 municipalities to the union
of 25 km buffers around Niseko United (OSM relation 14756845), Rusutsu
(way 1081650975), Furano (way 598421263) and Kiroro (way 1081650641).
Kiroro is conditional on a unique named winter-sports match in the Hokkaido
extract. The legacy resort rebuild keeps its original anchors. Exclude the
R3 code-table municipalities by region and name, 渡島, 檜山 and 岩内町.

The scan uses GSI DEM5A with bilinear DEM10B fallback. Skip voids. Each
edge-connected 15–35° pod must contain a connected 15–25° return spanning
150 vertical metres. Follow steepest D8 descent until leaving the band,
retaining the largest drop of at least 150 m per pod. Test its bottom
cell against the Run 23 mesh threshold plus one standard error (Kamikawa
in the Furano buffer, Shiribeshi elsewhere), then require an eligible
non-track OSM road within 2 km. The planner's road gate remains 1 km.

**Run 36 parcel resolution (26 December 2026).** Run 28 inherits this
resolver. Read April 2024 AMX geometry only. The municipal funnel classifies
each road pass once, before the forest and area gates.

- `no_tiles` means every fetched tile had zero features. `partial` includes
  populated tiles with no run intersection, a missing top, disconnected
  lots and groups over 500 ha.
- Start with the Run 32 ±0.004° window. Expand to the matched extent up to
  three times, at most 36 distinct z14 tiles total. Follow overlapping
  fragments across tiles using geometry alone. Reject seam slivers whose
  area divided by perimeter is at most one MVT grid step. An unresolved
  edge yields `window_truncated` and can never become an outline.
- `gap` means less than 95% length covered or an uncovered stretch over
  30 m that is not entirely within 10 m of OSM road or waterway linework.
  Record total uncovered metres and bases (short, road, waterway or
  unexplained). Every component must touch the run. Only mapped crossings
  may link disconnected components. Keep the top covered and publish only
  the original polygon union. Gaps stay empty, with a card note only.
- `ok` counts a geometric match. Require separate in-area and forest
  clearance for publication. A saved marker can survive a failed lot
  only when its 30 m buffer on each side independently clears both gates.
  `base_clear` describes the displayed geometry and `parcel_clear` the
  matched lot. Keep old IDs by top coordinate, then append new IDs in
  top-cell JIS, area and coordinate order. Stop on a lost published top.

For new scan outlines, run the polygon checker with osmium, the Hokkaido
OSM extract and all required AMX tiles. After verifying the source unions,
pin `SCAN_OUTLINE_SHA256` to `fingerprint(evidence)` in the checker. The
offline check binds each feature to its run and gap evidence.

Run 32 and Run 36 both found 84 pods, 35 snow passes and 22 road passes.
Matches rose from one to four. One window remains truncated, four had no
features, 13 had no intersection and zero failed the gap test alone.
Three local GSI checks covered 小樽市 (47), 洞爺湖町 (69) and 赤井川村 (81). The first two have full coverage. The
last has a 0.202 m gap below aerial resolution without OSM support. No
road or creek crossing was inferred. Keep withheld outlines and aerial
checks outside the published site. 小樽市 and 赤井川村 failed national
and protection forest screening. 洞爺湖町 and the original 泊村 match
failed containment. No new outline cleared. RB-001 remains a marker in
赤井川村 with the same overlay, no score and no verified badge. Its 69 m
corridor return differs from the wider pod's qualifying return.

Planner order defaults on this tab and is optional on other Hokkaido
tabs. Sort by count of the six verified gates descending, resort view
first, nearest edge distance ascending and drop descending. A view needs
a resort within 25 km and a positive terrain sight line from the high
cell to its summit or to the Yōtei rim (node 204683948 within 40 km).
The 30 m profile gives just 1.51 m minimum clearance to Yōtei. Terrain
models omit trees, weather and structures. See the three
`docs/snowrecon_belt_profile_*.png` checks sampled every 10 m from 30 m.

Use the Run 21 N03, A13 and Hokkaido OSM caches, osmium 4.4.0, pinned
Run 23 G02 archives and the Honshu geometry cache. Keep raw files outside
git. Refresh shared snowline inputs first. The belt builder runs its own
scoped view, route and lift checks. Verify the unchanged inventory before
publishing. Repeat the scan and compare the product including shard hashes.

```sh
python3 scripts/snowrecon_scan.py resort_belt
python3 scripts/snowrecon_merge.py
python3 scripts/snowrecon_guard.py consistent
python3 scripts/snowrecon_merge.py --check
python3 scripts/check_snowrecon_polygons.py
python3 scripts/check_snowrecon_privacy.py
python3 scripts/check_snowrecon_fresh.py
```

**Run 38 parcel-first discovery (26 December 2026).** Run the pod scan
first to populate the geometry cache. Then run
`python3 scripts/snowrecon_scan.py resort_belt --mode parcel_first`
before merge and validation above. Each mode preserves the other's IDs,
outlines and overlays. Run 28 can opt into the same mode when its region
and snow fits are configured.

The belt had 1,239 distinct z14 tiles with a ≥15° DEM cell within 2 km of
an eligible OSM road, above the 400-tile budget. Replay Run 36 from cache.
All 13 partial runs missed the fude entirely, so use each run as the seed
for its 1 km neighbourhood. Limit AMX reads for discovery to eligible
tiles there. The municipal counts in `parcel_first.funnel` include zeroes
outside that sample. The eligible column can count shared tiles twice.

| Selected tiles | Complete parcels | A13 clear | Islands | ≥150 m relief | Terrain | Snow | Road | Forest gate | Published |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|64|309|259|20|2|1|1|1|1|1|

Join substantial overlaps across buffered tile seams before rejecting
incomplete, out-of-area or A13-intersecting parcels. Use unsimplified
national and protection layers and reject any positive area. Only link
gaps ≤30 m entirely within 10 m of mapped road or waterway lines. Keep
the exact union, including holes. The two points in an assembly's `run`
are the DEM high and low cells. They do not describe a ski path. Measure
connected return and sustained steepness inside the union. Use the low
cell for snow and road access. The second qualifying island by relief
had only 100 m of connected return.

RB-002 in 赤井川村 joins 82 mapped parcels (115.77 ha). It passes all
six planner checks, with 199 m relief, 183 m return and a 5 m road
approach. Kiroro is 7.69 km away. Only Yōtei clears the terrain profile,
by 1.62 m. Run 41 measured 47,876.85 m² of OSM water (4.111583% of the
projected outline) at 落合ダム. This independently blocks land use.
Confirm tenure, access and permission to clear separately.
The Hokkaido forest viewer returned HTTP 403. The A13 screen and
prefectural code table cannot establish ownership.

Keep RB diagnostics in the belt product and its overlay shards. The
legacy dependency hashes cover the other outlines only. Run the polygon
checker locally with cached AMX, OSM, DEM, A13, N03 and resort sources
before updating the offline assembly and inventory fingerprints.

**Run 39 parcel sources (26 December 2026).** Leave
`SNOWRECON_PARCEL_SOURCE` unset for publication. The default `amx2024`
is the [SmartMaps PMTiles object](https://data.source.coop/smartmaps/amx-2024-04/MojMap_amx_2024.pmtiles)
dated 18 April 2024. Its geometry-only z14 cache keeps the existing
`amx-X-Y.json` names. The [MOJ 2026 release](https://www.geospatial.jp/ckan/dataset/houmusyouchizu-2026-1-72)
was published on G空間情報センター on 15 April 2026. See
`scripts/snowrecon_moj2026.json` for the 98 municipal ZIP URLs, byte
counts and SHA-256 digests. Select the 2026 resource in each package,
which also lists the previous vintage. 幌加内町 uses archive code 01439
and N03 code 01472.

Use the Run 36 environment, including the OSM extract, pinned N03,
DEMs and forest layers. Use an external `SNOWRECON_HONSHU_CACHE` with
several GB free. The preparation command downloads about 2.8 GB, verifies
the ZIPs in memory and indexes only referenced public-plane polygons.
The parser handles plane X as northing and Y as easting, including zones
XI–XIII in Hokkaido and the Honshu zones needed by published plots.
Arbitrary-coordinate sheets are excluded. The Digital Agency converter
requires GDAL bindings and writes attributes, so use the geometry-only
reader here. No ZIP, XML or parcel attributes go to disk. Each
`mojxml-2026-X-Y.json` contains whole geometries intersecting that tile.
An empty array means a checked tile with no geometry. A missing file
stops the comparison. The municipal selection limits what can be seen
across the outer boundary.

```sh
SNOWRECON_PARCEL_SOURCE=mojxml python3 scripts/snowrecon_parcel_compare.py --prepare
SNOWRECON_PARCEL_SOURCE=amx2024 python3 scripts/snowrecon_parcel_compare.py
SNOWRECON_PARCEL_SOURCE=amx2024 python3 scripts/snowrecon_scan.py resort_belt --dry-run
SNOWRECON_PARCEL_SOURCE=mojxml python3 scripts/snowrecon_scan.py resort_belt --dry-run
```

The paired report can populate missing 2024 tiles. Coverage columns give
2024 hits, 2026 hits and total sample points on a 16 × 16 grid per z14
tile inside each N03 mask. Use the clipped resort belt and, pending a
Run 28 definition, the eight full municipalities intersecting North44.
Outline columns give symmetric differences as percentages of published
area for the two reconstructions, then each reconstruction against the
published shape. Select features with more than half their area inside
the plot and union them. This spatial check can flag tile clipping,
quantization or OSM fallback footprints as well as actual survey changes.
It cannot certify lot identity. Review empty reconstructions separately.

Both vintages matched 4 of 22 road passes. 洞爺湖町 lost its match and
赤井川村 went from one to two. Keep XML for discovery with `--dry-run`
(including `--mode parcel_first`). Keep deck publication pinned to 2024.
Never switch unless every municipality retains at least as many road
matches and every outline difference above 1% has explicit review approval.
Then rerun both modes in order, preserve RB IDs, merge and check consistency.

For the annual refresh, check the SmartMaps listing, then the MOJ CKAN
prefectural organizations. Intersect current N03 with the scan masks and
published Japan plots, check ward and historical code changes, and update
the manifest from the newest resource of each municipality. Verify the
release and new digests independently. Update the source settings and
cache prefix together, rebuild in a fresh cache and repeat the comparisons
before changing any publication guard.

**Run 41 Japan land use (26 December 2026).** This is a historical map
screen, not legal advice. Confirm current boundaries, designation, clearing
rights and required filings with the Ministry of the Environment and
Hokkaido or the relevant prefecture before relying on it. No mapped overlap
does not establish development rights.

`jp_landuse` is independent of the A13 forest gate, scores, deck order
and the six All gates verified checks. Use the published base union (holes
preserved), then the source outline for four legacy cards. The Hokkaido
pool's 40 centres and RB-001 have no outline. Their point hits are hints
only and their verdict stays unknown. This revision has North-of-44 but
no separate north-scan inventory. Never buffer a point into a parcel.

- Block any positive area of 特別保護地区, 第1種特別地域, conservation special
  or wilderness protection, or wildlife special protection. Also block
  dissolved water above 0.1% **or** 500 m², before rounding. W01 dam
  points are reported separately and have no assumed lake area.
- 第2種 or 第3種特別地域 needs a permit. Ordinary park and wildlife zones
  are notice only. Subtract nested special zones from parent coverage.
  A block wins over all other evidence. Permit and unresolved zones show
  ?, blocked ✗, notice and none ✓. The dedicated filter uses those symbols.
- MLIT A10-15 layer 11 is the entire park, 12 special without class,
  13 special protection. No usable class layer was found in the Ministry's
  [public GIS](https://pl-moej.gisservice.jp/arcgis/apps/experiencebuilder/experience/?id=8ba29c091ba04870a8c7e5265fb9fb6c).
  Keep layer 12 unknown and continue measuring water. A10-10 national
  geometry supplies historical park names only. T07, MP-02 and MP-05 have
  no matching name there. A11-15 layers 14/15/16 are conservation,
  wilderness and special. A15-15 uses A15_004 codes 1 and 2 only.
  Treating wildlife special protection (`A15_004='2'`) as blocked is
  a deliberate conservative screening choice. It does not establish a
  legal prohibition. Older designations may have expired or changed.
  Ignore ordinary park remainders below 1 m² after subtracting special
  zones. All positive special-zone overlaps still count.

Source versions and SHA-256 digests are under `sources` in
`data/snowrecon_landuse.json`. The full manifest is pinned by
`LANDUSE_SOURCES` in `scripts/snowrecon_inputs.py`. Keep all downloads
outside the checkout. Use `SNOWRECON_LANDUSE_CACHE` or `--cache` (default
`/tmp/sr41`). For a refresh, review hashes and designation allowlists
before replacing the pin. The pin is SHA-256 of Python
`json.dumps(sources, sort_keys=True).encode()`.

Credit the processed overlays to MLIT 国土数値情報 and retain the
[MLIT terms](https://nlftp.mlit.go.jp/ksj/other/agreement.html) and each
edition's use conditions. [A15](https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-A15.html)
and [W01](https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-W01.html)
are marked non-commercial. Confirm rights before commercial use.
Retain OpenStreetMap attribution and check ODbL share-alike obligations
when redistributing derived databases.

- [MLIT 国土数値情報](https://nlftp.mlit.go.jp/ksj/) archives use
  `https://nlftp.mlit.go.jp/ksj/gml/data/{code}/{edition}/{version}_GML.zip`.
  For prefectures 01, 03–07, 10, 15 and 20 cache A10, A11 and A15
  (2015) as e.g. `A10-15_01.zip`, edition A10-15. Cache N03-20260101
  (edition N03-2026) as `N03_01.zip` etc. for coverage checks.
  National W01-14 (2014) and W09-05 (2005) use `W01-14.zip` and
  `W09-05.zip`. Save A10-10 (2010) as `parks.zip` and the
  [v3 name list](https://nlftp.mlit.go.jp/ksj/gml/codelist/NaturalParkNameCd-v3_0.html)
  as `names.html`.
- © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright),
  ODbL. [Geofabrik](https://download.geofabrik.de/asia/japan.html) 25 Dec
  2026 extracts saved as `hokkaido.pbf`, `tohoku.pbf`, `chubu.pbf` and
  `kanto.pbf`. Assemble water, reservoir and riverbank polygons including
  multipolygons with `osmium==4.4.0` (builder only). Measure clipped
  intersections in the outline centroid's UTM zone.

After any source outline, screen pool or belt refresh, run
`python3 scripts/snowrecon_landuse.py`, `python3 scripts/snowrecon_merge.py`,
then `python3 scripts/snowrecon_guard.py consistent` and the polygon,
privacy and freshness checks. The scan command also accepts
`--landuse-cache DIR` to run the measurement after publishing its outlines.

**Run 21 Hokkaido re-screen (25 December 2026).** The private input is
`east-rescreen-11dec` at the winners' pinned revision. The December 23 V2
`score.cfg` reads `config.json` and has no shortlist score floor, so
`SCREEN_MIN = 60` is the reported fallback. The upper bound of 70 is exclusive.
Exclude winners, audited, ruled-out, rejected and unresolved entries, the
Iwanai exclusions and N03 points in 渡島, 檜山 or 岩内町. Export only candidate
IDs, numeric locations, area, drop and original scores. No source labels.

Use the same A13, N03 and route caches as the Japan builders, with Python
`osmium` and the Hokkaido OSM extract under `$SNOWRECON_ROUTE_CACHE/osm`.
Set `SNOWRECON_MODEL` to the trusted V2 directory. Rebuild in this order.

```sh
REF=e1c3715888d81bcb775dba46fe92f610941113e1
python3 scripts/snowrecon_snapshot.py --screen --repo "$REPO" --ref "$REF"
python3 scripts/snowrecon_screen.py
python3 scripts/snowrecon_merge.py
python3 scripts/check_snowrecon_fresh.py
```

Require a single stitched MOJ face containing the pin within 1% of the
source area. Use the municipal forest screen, the nearest named Hokkaido
deck within 60 km and the unrounded minimum GSI elevation inside the lot.
Require verified base clearance, a passing regional floor, no sustained
>35° run, ≥150 m of 15–25° return, a feasible ≤25° cat route and a mapped
road within 1 km. Unknowns never pass. Promotion establishes neither
ownership nor availability.

Run 23 rechecked 40 candidates. Of 25 matched outlines, five passed
the floor, 13 failed and seven lacked a named deck within 60 km. Each
floor pass lacked verified forest clearance. W7-13 passed the other five
gates but its lowest cell 65422428 has 107 cm, below Kamikawa's 136.81 cm
lower bound. No promotions. Five existing plots pass all six gates
(B3-06, MP-01, MP-08, N44-10 and RN-07).
No geometry or overlay was added. The `#snowrecon-hokkaido-screen` tab
explains the empty result. On existing Japan and Hokkaido tabs, ✓ counts
all six verified gates. **All gates verified** applies the six required
filters and sorts resort views first. Reset restores the original deck.
A future nonempty run requires publishing and checking the new outlines,
neighbors and overlay shards before releasing the cards.

**Run 10 Japan checks (25 December 2026).** Honshu’s separate generator
owns the `HON-*` forest records. The Hokkaido/Iwate refresh preserves them.
Honshu has no resort rows. Its planner uses the original base and ski-through
statuses with a null resort view. These fields only affect the
card and planner. Run the following from the repository root with Shapely 2,
Fiona, pyproj, NumPy, Pillow and the existing SnowRecon dependencies.

```sh
python3 scripts/snowrecon_forest.py
python3 scripts/snowrecon_resorts.py
python3 scripts/snowrecon_merge.py
python3 scripts/check_snowrecon_polygons.py
python3 scripts/check_snowrecon_privacy.py
```

Keep source material outside Git in `A13_DIR` (default `/tmp/a13`).
Use MLIT [A13](https://nlftp.mlit.go.jp/ksj/gml/data/A13/A13-15/)
`A13-15_01_GML.zip` and `A13-15_03_GML.zip` (2015 layers 08 and 10).
Cache [N03](https://nlftp.mlit.go.jp/ksj/gml/data/N03/N03-2025/N03-20250101_01_GML.zip)
as `n03.zip` for district assignment and to recheck changed outlines against
渡島, 檜山 and 岩内町. Use the published unions, including assemblies,
and the original outlines for four Japan cards missing from the map bundle.

**Run 12 municipal screen (2026-12-25).** Three DNS retries for
`www.fics.pref.hokkaido.lg.jp` failed. The [道有林課 download page](https://www.pref.hokkaido.lg.jp/sr/dyr/DOP.html)
directs users to the [森林資源コード表](https://www.pref.hokkaido.lg.jp/fs/9/4/1/4/8/0/4/_/森林資源コード表.pdf)
for districts and municipalities. Table 1 (令和3年度末) has 76 entries,
including (苫小牧市) and (千歳市). Keep the PDF as `A13_DIR/codes.pdf`
and [MLIT N03](https://nlftp.mlit.go.jp/ksj/gml/data/N03/N03-2026/N03-20260101_01_GML.zip)
as `A13_DIR/N03-20260101_01_GML.zip`. Both SHA-256 digests are in
`data/snowrecon_doyu_municipalities.json`. The requirements pin pypdf for the
cached source test. Keep both downloads out of Git.

Match N03_002 and N03_004 to the table's region and municipality (網走
is now オホーツク). Dissolve fragments by that pair. A whole lot more
than 50 m inside one unlisted municipality gets 道有林 0% with
`doyu_basis=municipality-absent`. The local projection is azimuthal
equidistant. Listed, ambiguous and unknown locations remain unverified
without polygons. Names separated by / identify nearby municipalities.
Known 国有林 or 保安林 overlap blocks base clearance regardless of 道有林 status. Ski-through still needs 道有林 evidence.
The 50 m test certifies the lot only. Ski-through uses the existing
500 m A13 calculation assuming empty 道有林, so recheck off-lot area
near boundaries. Rounded 0% A13 values can hide small overlaps.
The polygon checker repeats containment with the cached archive. Offline
CI pins the exact outlines, table and assignments. Refresh its fingerprint
only after checking a new overlay. Refresh the deck and v2 input stamps
when the forest hash changes.

The [ほっかいどう森まっぷ](https://hokkaido-forest.geocloud.jp/webgis/)
viewer was under maintenance. Retry FN-02, N44-10 and RN-10 when it
returns. [General private forest](https://www.pref.hokkaido.lg.jp/sr/srk/252373.html)
cannot establish 道有林 absence. The older percentages from PR #31 in
`data/snowrecon_decks.json` never determine the current gate.

**Run 33 — 道有林 recovery.** Source © Hokkaido, Hokkaido Open Data,
[道有林課 R3 district boundaries and code table](https://www.pref.hokkaido.lg.jp/sr/dyr/DOP.html).
Run `python3 scripts/snowrecon_doyu_watch.py` locally or see
`data/snowrecon_doyu_watch.json`. HTTP 0 means no response. An unreadable
DOP page conservatively keeps the maintenance flag on. Daily refresh opens
one recovery issue after DNS, a ZIP 200 and a confirmed end to maintenance.
During an Actions outage, run the watcher manually and publish both the
data file and its identical docs mirror. The Hokkaido tab shows the last
check date and recovery status from the mirror.

With the pinned N03 and A13 caches in A13_DIR, run
`python3 scripts/snowrecon_forest.py --doyu-polygons [--cache DIR]`.
The optional directory holds only the raw district ZIPs. Keep them outside
the repo. Check the printed layer schemas and SHA-256s. The committed
GeoJSON uses all 13 R3 districts, dissolved by district, clipped to 2 km
from Japan plots and screen centres, simplified at 2 m in UTM 54N.
A null geometry means no intersection with the clip. Only the district
code, vintage, source URL and archive hash accompany each geometry.
The collection records the datum method and clip input hashes. Move stale
copies aside before rebuilding. Reuse the copy offline for forest and
Run 21 gates. Refresh downstream products in dependency order, run merge,
replay the screen and run `python3 scripts/snowrecon_guard.py consistent`.
Stop on any conflict with Table 1.

Tokyo XI–XIII use EPSG 30171–30173. Transform to 6668 with TKY2JGD
when available, otherwise Helmert. Before publishing restored coverage,
verify three identifiable boundaries against GSI seamless photos at z17.
Without municipal proof, missing or uncertain district coverage leaves both
checks unverified. With polygons, an edge within
2 m (grid) or 15 m (Helmert) of a 道有林 boundary leaves both checks
unverified. Never infer absence from general private forest. Base clear
requires zero overlap with all three forests. Ski-through requires ≥100 m
of shared edge with private 保安林 in the outer 500 m after subtracting
national and prefectural forest. Neither check grants legal rights.

© OpenStreetMap contributors. Refresh the cached JSON in `A13_DIR/resorts`
by removing the four ID files before running the resort step. Niseko
relation 14756845, Furano way 598421263 and Rusutsu way 1081650975 must
retain `landuse=winter_sports`. Yōtei node 204683948 must retain
`natural=volcano`. Distances run from the centroid to the nearest resort
edge. GSI DEM5A with DEM10B fallback supplies the high points. Sight lines
use a 1.7 m observer, 30 m samples and refraction 0.13. Use the Yōtei node
for the 40 km cutoff. It lies in the crater, so aim at the highest GSI DEM
cell within 1 km of the node (1,893.8 m in this run). A view bonus needs a visible target and resort distance ≤25 km.
Null means missing evidence. Iwate gets only A13. Never feed these results
into scores or ranks.

**Run 47. How a run adds a card section**

Runs 43–46, 35, 40, 22 and 30 should add an entry to `SNOW_SECTIONS`
in `docs/index.html`. The card already places the verdict and map or slides
above the registry, then the editable notes and decision buttons below it.
Leave the template, deck filters and six verified gates alone.

```js
{key:'example', title:'Example', order:70,
  available:r=>r.example!=null,
  summary:r=>r.example.status || 'Unverified',
  render:r=>'<p>'+escHtml(r.example.detail)+'</p>'},
```

Choose a stable, unique key and a numeric order before deck notes (100).
Use a short plain-text summary. The registry escapes it, sorts available
entries and wraps each renderer's HTML in a native `<details>`. Escape
dynamic text inside the renderer. Keep IDs unique, preserve unknowns and
test both a supported deck and a deck without the evidence. For example,
Run 41 land use and Run 42 permits share `forest`. Both checks remain in
`checklist`. Heavy permits also appear in the verdict without changing the six gates.

On phones all sections start closed. Above 700 CSS pixels only the
checklist starts open. A toggle saves that key on the device in
`snowrecon_sections_v1`. Open `#snowrecon?open=terrain,access` to show
only those sections or use `open=` to collapse all. Linked views leave
saved section preferences intact and update the link as sections change.
Tap the verdict to open and scroll to Checklist.

**Run 7 Plot Swipe planner.** Open Filters to cycle each chip through off,
required and required or unknown. Required accepts only ✓. Allow unknown
also keeps ?, which never earns a pass. The checklist counts passes among
known results and lists unknowns separately. The Lasts to refill check compares V2 terrain capacity with the mean storm
interval. It stays out of the filter bar. Missing values remain unknown.
The scan median refill is separate. V2 scores are unchanged.

**Run 9 terrain capacity.** In the December 23 model, `score.capacity(t, st)`
returns a dictionary. `capacity` stores its `ac_per_day`, the daily track
footprint in acres (riders × laps_per_day × track_width_m × ski_m / 4046.856).
`capacity_days` stores `days_without_refill`, connected_ac × usable_share
divided by the unrounded daily footprint. Both outputs use the model's own
two-decimal rounding. The model also estimates three- and five-day refill
probabilities separately from the mean interval comparison.
A check passes when days without refill ≥ mean days between storms.
This comparison estimates how long fresh terrain lasts for the modeled group.
Regenerate with the western
`--metrics-only` command below and the original cached station observations.
Matches with missing series or a changed interval receive null capacity.

- Base floor uses the western V2 screen. McCall below 1,700 m fails and
  stays last in every sort. Oregon and Nevada have no configured minimum.
  Without a western region and measured base, the result is unknown.
- Steep passes when there is no sustained >35° run (100 m or longer).
  Return requires at least 150 m of connected 15–25° vertical. Both use
  the terrain summary. Road requires `osm_road_m` ≤1,000 m. Lift uses V2
  `lift`. The US WA/IRA check needs PAD-US evidence and rejects the
  `private-base+blocked` track. It does not establish legal access.
- The optional Run 5 route panel supplies `cat.feasible` and
  `tracked.feasible` from the route file. Compare shows
  `cat.cat_route_km` and `cat.round_trip_m_per_km`. Japan flags
  `jp_base`, `jp_skithru` and `jp_view` require explicit booleans on a
  Japan plot. Missing route, road and Japan fields stay unknown.

Example: `#snowrecon-or-id?req=floor,steep&allow=cat,sxs&sort=met`.
Sort accepts `rank` (original deck order), `met`, `score`, `view` or Hokkaido `planner`. Remaining
chip keys are `return,road,lift,public,jp_base,jp_skithru,jp_view`.
The hash overrides `snowrecon_filters_v1`. A link such as
`?plot=ORID-001#snowrecon-or-id?req=floor` opens the excluded card
without counting it as a match. Use Next to browse without voting.
Compare saves up to three plot IDs in `snowrecon_compare_v1` locally.
Select a column heading to return to that plot’s live map.

Live ski-terrain plots from the private repo `Horizon88/snowrecon`
(branch `codex/candidates-layer`) are merged as `src:snowrecon` land rows.
They have no asking price. A re-run replaces only those rows. Ruled-out,
rejected, audit-failed and unresolved plots stay out, including Montana
Flint Creek (high US-scale score, still unresolved). The public app stores
location, size and terrain metrics only — never owner names, addresses,
registry (登記) records or liens. Iwanai Resort (SR-OG064) and the Iwanai
331 lots are left out. Hokkaido plots that have a terrain picture carry
`image` (a path under `docs/img/snowrecon/`); the merge puts that path in
`imgs`, and Triage shows it with object-fit contain so the portrait frame
is not cropped. Each plot also has a close and a wide aerial JPEG in the
same folder (`<id>-near.jpg`, `<id>-far.jpg`), written by
`scripts/snowrecon_aerial.py` from GSI seamless photos in Japan and NAIP in
Montana, plus a slope-angle JPEG (`<id>-slope.jpg`) from
`scripts/snowrecon_slope.py` on the same close frame. Lot boundaries are
drawn on those three frames from `data/snowrecon_outlines.geojson`, which
stores the outline geometry and the plot id only. A card with no boundary
keeps a marker. `scripts/snowrecon_context.py` adds the nearest public OSM
road (magenta, with the distance and road type on the card), the nearest
ski area (straight-line km, and a driving figure when the public router
answers), and a regional aerial about 20 km across (`<id>-region.jpg`).
Card order is the terrain picture (Hokkaido), the close aerial, the wide
aerial, the regional aerial, then the slope map. Japan cards also carry a
forest line from MLIT A13 (Heisei 27): the share of the lot that is protection
forest (保安林) and national forest (国有林), and whether national forest sits
upslope within about 2 km. National forest is hatched on the wide and regional
aerials. The figures are in `data/snowrecon_forest.json`. North-of-44 and
multi-parcel cards are in `data/snowrecon_decks.json`; `snowrecon_merge.py`
rewrites them into the listings on each run, with the same checks as the
other SnowRecon rows. SnowRecon cards load only those files. A photo that fails to load
is dropped from the card instead of left as a broken slide. Hokkaido was replaced on 11 Dec with the east-rescreen
(58 plots, `east-rescreen-11dec` commit `e1c3715`). A core whose east-facing
part is larger than its north-facing part is described as an east-facing
core. Shintoku 60-1 (W7-02) stays at 68.3 and is marked weaker, so the merge
keeps that weaker plot under 70. Iwate rows stay in the Japan deck.

The default deck (`#snowrecon`) opens on Japan: Hokkaido and Iwate, tag
`src:snowrecon`. Tabs at the top of Plot Swipe switch to Montana
(`src:snowrecon-us`) or Elsewhere, and the last tab is remembered on
that phone. `#snowrecon-us` still opens Montana. `snowrecon_merge.py`
writes that split, so the daily refresh cannot put Montana on the Japan
tab. Keep and Pass still use `shortlist_v1`, `triaged_v1` and
`archives_v1` in this browser. They are not committed unless Sync is
connected or the stars are pasted back into `docs/decisions.json`.

The daily refresh does **not** have access to the private repo. It re-merges
the committed snapshot:

```bash
python3 scripts/snowrecon_merge.py
python3 scripts/clean_listings.py   # src:snowrecon is exempt from the no-price drop
```

To pull newer winners, on a machine that can read SnowRecon:

```bash
python3 scripts/snowrecon_snapshot.py \
  --repo /path/to/snowrecon \
  --resort-csv /path/to/snowrecon/search-data/ski-resort-layer-2026-12-10/resort-ranking.csv \
  --ref <commit sha>
python3 scripts/snowrecon_merge.py
```

The snapshot reads `data/candidates.geojson` and keeps pins on the shortlist,
ski-resort, old-ski-area and protection-forest lists with score ≥ 70 and a
passing floor. Commit `data/snowrecon_winners.json` with the merge. In the
app, open **🎿 SnowRecon** and then **🃏 Triage**.

### SnowRecon core helpers

Import shared helpers from `snowrecon_core` in scripts or `scripts.snowrecon_core`
in package code. Keep the daily merge independent of geospatial dependencies.

- Use `tile_xy(lat, lon, z)` for fractional XYZ tile coordinates. For heights in
  metres use `elev_at(lon, lat, zoom=None)`. Japan uses GSI DEM5A z15 then
  DEM10B z14 at voids. The western US uses Terrarium. Explicit coarse zooms
  sample the requested level. A missing height is `None`. Keep grid stitching
  and RGB decoding in `snowrecon_dem`.
- `sample_line(line, step_m)` includes endpoints and retains voids.
  `sample_polygon(polygon, step_m)` returns valid interior samples, trying
  a representative point if the grid gives none.
- Select `crs = local_crs(lot)` once from the centroid. Use the same UTM zone
  for `to_metres(geom, crs)` and `from_metres(geom, crs)` across the group.
  `hav_km(a, b)` takes two (latitude, longitude) pairs. Preserve the existing
  local offsets, JGD2011 equal-area and UTM 11N screens on replay.
- `overpass(query)` retries mirrors and caches complete responses by query
  hash under `/tmp/sr-context/overpass`. Remove the matching entry and any
  derived caller cache to refresh. Pinned resort objects use `osm_object`
  for the full OSM member tree.

Run 54 retains the old caller imports and adapters for one release, including
forest’s z13 `elev_at`, `to_m`, context’s `to_metres`, snapshot’s `hav` and
snowline’s `distance`. Remove deprecated aliases in the release after Run 54
once dependent branches have migrated. Run
`python3 scripts/check_snowrecon_core_usage.py` before submitting changes.

### SnowRecon CI

`snowrecon-checks` runs on relevant PRs and pushes to main, including edits to
`docs/index.html`. Python 3.11 runs the offline SnowRecon tests, privacy, polygon
and freshness checks. Node 20 runs the map and shard UI tests. The Chrome check
uses checkout fixtures and live tiles. It becomes blocking on 2027-01-01 UTC
after the first week. The workflow has read-only access and needs no secrets.

Run `python scripts/check_snowrecon_fresh.py` to identify stale products.
Follow the printed rebuild commands upstream first, then check again. The
`_inputs` hashes cover committed files only. Overlay summaries represent their
shard families, with coverage checked by the privacy and polygon checks.
Register a new product, its inputs and rebuild command in `PRODUCTS` in
`scripts/snowrecon_inputs.py`. Call `stamped` in its writer and `payload` before
iterating IDs. Missing stamps warn during migration. Invalid or stale hashes
fail. Rebuild from source instead of editing hashes by hand.

Daily refresh saves SnowRecon listings in `$RUNNER_TEMP` before merging.
It checks IDs, explicit deck retirements, required fields and privacy after
the merge and again before committing. A failed merge or check restores the
saved rows through the shard writer and logs a warning. Other refreshes stay
intact. A failed save or restore stops publication. Keep the merge, guard and
their local dependencies standard-library only. The isolated merge test
disables site packages and exercises a forbidden import in a temporary copy.

### SnowRecon Honshu

Open `#snowrecon-honshu`. The December 25 inventory contains 36 sites, including
three within 80 km of Morioka. A disused lift can be part of an operating resort.
These leads establish neither closure nor permission to enter, clear or ski.

* © OpenStreetMap contributors (ODbL). Query both Overpass mirrors for
  disused/abandoned aerialways and winter sports areas in the two boxes in
  `snowrecon_honshu.py`. Keep ways in JP-02/03/04/05/06/07/15/20, excluding
  station buildings and pylons. Group transitively within 1 km. Prefer the area
  name, then the first named way. Morioka distances are great-circle distances
  from station node 3647437876 (盛岡) to the highest lift endpoint.
* Use GSI DEM5A with DEM10B fallback. Base/top span the lift endpoints. The
  footprint maximum is reported separately. The trusted December 23 V2
  `score.cfg["floor_m"]["JP"]` is 100 m. Apply it to the top for this screen
  only. Prefer a Honshu override, then Japan/JP, otherwise use the 800 m
  planner fallback. No V2 scores. Order by descending top then ascending km.
* Assign HON numbers in ascending minimum OSM way ID order, independent of
  display rank. Reuse published IDs by way overlap. Review splits, merges and
  removals before changing any saved identity.
* Use the MOJ AMX April 2024 z14 fude tiles. Publish a union only where the
  complete lift network is covered inside the fetched tile window. Otherwise
  the marker and diagnostic outline use the lift top and OSM area or 150 m
  line buffer. Empty neighbor collections indicate no nearby linework in the
  clipped window. Only geometry leaves the parcel decoder.
* Use MLIT A13-15 layers 08/10 for national and protection forest. Any area
  overlap blocks the screen. Without prefectural data, no site clears and
  private ski-through stays unverified. The [JMA station table](https://www.jma.go.jp/bosai/amedas/const/amedastable.json)
  supplies the nearest snow station. Match its name and coordinates to the
  JMA normals block and take 年 / 最深積雪 in cm, display only, null if missing.

Run from the repository root with `SNOWRECON_MODEL` pointing to the V2 directory
containing config.json. Without it the publisher uses the dated JP snapshot.
Place the eight A13-15_NN_GML.zip files under `A13_DIR` (default /tmp/a13).
Use a fresh `SNOWRECON_HONSHU_CACHE` (default /tmp/sr-honshu) when refreshing
sources. Roads can use Overpass or local Geofabrik extracts with pyosmium,
`$SNOWRECON_ROUTE_CACHE/osm/tohoku.osm.pbf` (default /tmp/sr5-routes) and
`$SNOWRECON_HONSHU_CACHE/chubu.osm.pbf`.

```sh
python3 scripts/snowrecon_honshu.py
python3 scripts/snowrecon_merge.py
python3 scripts/check_snowrecon_polygons.py
python3 scripts/check_snowrecon_privacy.py
```

The first command runs only Honshu through seeds → polygons → forest →
terrain → nearest public road → cat/SxS routes → road context and JMA.
Road starts are needed before routing. Use these scoped helpers, since the
standalone forest and context entry points rebuild other inventories.
Lift shards are fetched on demand, separately from Lines and routes.

### SnowRecon western public land

Open `#snowrecon-or-id` and `#snowrecon-ruby` on the live map. Keep the
December 23 western scan and V2 model private. For offline checks, install
`python -m pip install -r requirements.txt` in a fresh environment. This includes
the PAD-US pins pyogrio 0.11.1 and pyproj 3.6.1. For the private scan and model
use Python 3.11+ with Shapely 2.1+ in a separate environment.

Download the OR, ID and NV `PADUS4_0_State_XX_GDB.zip` archives from
[USGS ScienceBase, PAD-US 4.0 State Downloads](https://www.sciencebase.gov/catalog/item/652d4f80d34e44db0e2ee45c)
([DOI](https://doi.org/10.5066/P96WBCHS)). Extract the three
`PADUS4_0_StateXX.gdb` directories directly under an external cache
`$PADUS`. Never commit source archives, databases or private scan data.
The first command converts only USFS/BLM Fee and WA/IRA Designation records.
Omit `--convert` to reuse the cached GeoPackages. The SHA-256 hashes in
`data/snowrecon_publicland.json` identify those local files. A fresh conversion
can change GeoPackage timestamps and hashes.

```bash
python scripts/snowrecon_publicland.py --padus "$PADUS" --convert
python scripts/snowrecon_west.py "$SCAN" "$MODEL" --metrics-only
python scripts/check_snowrecon_privacy.py
python scripts/check_snowrecon_polygons.py
python -m pytest -q tests/test_snowrecon*.py
node --test tests/test_snowrecon_map.js
node scripts/check_snowrecon_browser.cjs
```

Both build commands run offline. The second uses cached DEM and SNOTEL
observations, checks ID order and geometry, and preserves legacy matches,
outlines and neighbor files. Browser checks require Playwright, Chrome and
network access to tiles.

The 1.3 km screen uses UTM 11N. Fee distance and unit refer to the nearest
USFS or BLM feature. A null distance means no feature in range. Null evidence
means unverified. Shared length counts coincident boundaries only. Separate
mapping sources can leave gaps or slivers even where lines look adjacent.
The 200 m threshold excludes Wilderness (WA) and Inventoried Roadless Area
(IRA) segments. Blocked means a restriction within 50 m without unrestricted
fee land that close. These labels establish neither access nor permit rights.
The December model defines its adjacency term in `score.land()`, with no
federal weight in `score.cfg`. For a qualifying estimate the screened edge
serves as a recreation proxy. Any WA/IRA within 50 m suppresses the bonus.
None of the 58 outlines qualified in this run. Review new agency unit names
before extending the privacy allowlist.

**Picks are one list.** A Plot Swipe Keep and a ★ shortlist star are the same
pick. Keeping a card stars it (★ chip and the Winners strip). Starring a
listing in the main app marks it Keep, so Triage does not show it again as
untriaged. Skip does not remove a star; un-starring does. Only the picked
URLs are stored, not the catalogue. On a phone and a desktop with **☁ Sync**
connected, picks follow the same room as deals and archives. Without Sync,
picks stay in this browser until **📋 Copy archives + stars** is pasted back
and committed into `docs/decisions.json` `keep` (union with the keeps already
there). That committed file is what every device loads.

**Interpreting the delta:** `dotproperty_merge.py` fully *replaces* its own source each
run, so its "new rows" count is inflated by re-churn — it is **not** all net-new market
inventory. The signals that actually matter are the **nominee** and **distress**
deltas and the FazWaz/PropertyHub new counts. Other scrapers exist for non-Thai
sources (Japan/Canada mountain, Chile, Argentina, Portugal, Poland, etc.).

### 6c. Georgia ski chalets (non-Thai, runs from the daily-refresh workflow)

`python3 scripts/georgia_ski.py` adds Georgia (the country) houses, cottages, villas and plots
within 15 km of a lift base (20 km in Svaneti) at Gudauri, Bakuriani, Mestia (Hatsvali, Tetnuldi)
and Goderdzi. The lift bases are the region `GE` entries in `scripts/ski_resorts.json`.
It is a step in `.github/workflows/daily-refresh.yml`, right after Cyprus, and is not part of
`th_daily.py`. While Actions is down, run it by hand, then `clean_listings.py`.

- **Source:** geplace.com only (plain HTML, one detail page per house or plot, no relay).
- **Not used:**
  - korter.ge is excluded by owner decision: it sits behind a Cloudflare challenge, and we don't
    route it through the relay's headless browser.
  - myhome.ge and ss.ge are Cloudflare-blocked and not called.
  - sivrce.ge loads its listings client-side.
- **Rows:** `rb` is `src:georgia-ski-geplace`. A re-run replaces only rows whose `rb` starts with
  `src:georgia-ski`, never the `src:je-alpine-georgia` rows.
- **Land status:** geplace's "Land status" is kept in `land_status`, and every row shows it.
  - Agricultural: `ag_land: true`, `warn` "🚜 agricultural, foreigners can't own" and
    `foreign_friction -40`, because foreigners cannot own it.
  - Non-agricultural: the perk "✅ non-agricultural land".
  - Not stated: `warn` "land status unknown, check the registry".
  - The "🏔 Georgia ski chalets" hunt leaves agricultural plots out but keeps houses on agricultural
    land, with their warning.
- **Guard:** exit 2 and keep yesterday's rows if any page fails, a price is in an unknown currency,
  the scrape finds no rows, or it finds fewer than 80% of the rows already held.

### 6c-it. Italy ski-town and coastal homes (non-Thai, runs from the daily-refresh workflow)

`python3 scripts/italy_homes.py` adds Italian houses, chalets and advertised building plots in
Dolomite and Alpine ski towns (Cortina, Val Gardena, Alta Badia, Livigno, Courmayeur,
Breuil-Cervinia, Sestriere, ...) and a few coastal towns. The town list is `TOWNS` in the script.
It is a step in `.github/workflows/daily-refresh.yml` after Georgia, not part of `th_daily.py`.
Offline tests: `python3 scripts/check_italy_homes.py`.

- **Source:** gate-away.com only (plain HTML town searches, then one detail page per listing for
  the euro ask, type and Google Maps pin). POA listings, apartments, commercial property and
  generic/agricultural land are skipped. "Building plot" is the advertiser's label, not a
  verified permit.
- **Plot size:** detail pages give houses' plots as "Garden" and plots' as "Land"; both feed `plot_m2`.
- **Duplicates:** one property can be listed under two Gate-away ids; the scraper keeps the lowest
  id per pin (4 dp), euro ask, type, living area, plot and beds. Many pins are an approximate
  town pin (`loc_approx`) shared by unrelated listings, so pin and price alone are not enough.
- **Rows:** `rb` is `src:italy-homes`; a re-run replaces only those rows.
- **Guard:** exit 2 and keep yesterday's rows if a search page fails or is truncated (after 3
  tries), pagination is incomplete, a card links to another town, or it finds fewer than
  max(10, 80%) of the rows already held. A detail page that 404s is skipped.

### 6d. Tax & residency atlas (`docs/atlas.json`)

The detail panel's 🧾 Tax & residency block reads `docs/atlas.json`: per-country land
access for foreigners, tax system and top rate, the tax-residency trigger, Thai treaty,
whether keeping a home can make you resident, and special regimes. It is generated from
the private research repo `Horizon88/ai-repo` (`node build_export.mjs` there writes
`exports/atlas.json`), then here:

```bash
python3 scripts/atlas_sync.py ../ai-repo/exports/atlas.json
```

Edit facts in ai-repo, not here. This repo is public, so per-passport notes are not copied.
A country in `listings.json` with no atlas entry is printed by the script and shows no block.

## 7. Live target — Khao Thong ฿120M sea-view parcel (Krabi)

The one active acquisition. Saved in `docs/saved_plots.json`.

- **What:** ~23 rai hillside **sea-view** assembly of two adjoining Chanote deeds —
  **54240 (land no. 27, 21-3-4.5 rai)** + **50861 (land no. 26, ~1-3-6.3 rai)**,
  Khao Thong, Mueang Krabi. Map sheet 4725 III 7202-00. Coords ≈ 8.1706, 98.7507.
- **Ask:** ฿120M (≈ $3.33M, ≈ $88.5/m²) via **Pawinee Real Estate**, cross-referenced
  to a Facebook listing. Treasury value only ฿390/sqwa (understated for view land).
- **Site facts (owner-confirmed from Google Earth profiles):** slope ~**25%**
  (moderate — buildable, below the EEA/EIA steepness trigger), **road reaches** it
  from the **west** (access is mid-slope on the left, *not* the south), sea view over
  Phang Nga bay to the **south/downhill**, high ground to the **north**. Buildable
  across most of the ~145 m depth.
- **Fair-value read:** view-matched comps put fair ≈ **$139/m² ≈ ฿189M**, so the ฿120M
  ask is ~**63% of fair** — a genuine discount, not a stretch.
- **Bid state:** owner already bid **฿70.5M (฿3M/rai)** → **no reply** (an underbid).
  Standing advice: open **฿95–105M**, conditional on due diligence + survey.
- **Rental:** neighbour Airbnb villas (rooms/27970506 ≈ $500–750/night, near-full)
  prove the location books. Plan is one trophy villa @ ~$2,000/night (land/lifestyle
  play, ~2.5–3% yield) rather than a 23-villa development (EIA/capex/absorption risk).

### Deliverables already produced for this target
- **Site layouts** (3 schematic masterplans) → `docs/plans/khao-thong-site-layouts.html`
- **Lawyer DD instruction** (scoped to deeds 54240/27 + 50861/26 only) →
  `docs/plans/khao-thong-dd-request.html`
- **Surveyor RFQ** for 1 m contour survey (Thai, To: ThaiSurveyor, From: Siriprapa) —
  delivered inline in chat, not yet saved as a file.

## 8. Known issues / gotchas

- **Filter names were a trap (now fixed):** 💎 **"Cheap for area (value)"** = bottom-
  quartile $/m² (`distressed` bool); 🔥 **"Forced-sale signals"** = `distress` ≥ 30.
  They check *different* fields. The `distressed` bool was historically never set on
  any row, so 💎 matched nothing until clean_listings.py was fixed to compute it.
- **Province spelling varies by source** — `Phangnga`/`Phang Nga`, `Prachuap-khiri-khan`/
  `Prachuap Khiri Khan`, etc. Don't assume a single canonical string when filtering.
- **GitHub Actions is broken account-wide** (all scheduled runs fail at startup /
  billing). Don't rely on cron via Actions; refresh is manual or via a Claude Code
  Remote Routine.
- **Some PropertyHub bulk "southern" listings are actually central-Thailand
  industrial-estate land** (mislabelled by coords; the Thai title names give it away,
  e.g. Kabin Buri / Chachoengsao). Ignore those for a coastal-view hunt.
- **DotProperty syndicates FazWaz** — same plot, different URL; the merge dedups by
  coords+price, but expect churn in its row count.
- Lazudi is captcha-walled → use the browser extension capture flow, not the relay.
  BAM's NPA list is the public JSON API above, not the SPA HTML.
- **Coastal forced-sale feed:** `scripts/th_auction_scrape.py` (Krungsri Property NPA,
  `src:krungsri-npa`) scans Phuket, Surat Thani, Krabi, Trat, Phang Nga, Prachuap and
  Chonburi by default (`--provinces coastal` adds nine more). It is manual / not on cron.
  Krungsri's crossed-out price is the bank's own normal price, not an appraisal: it goes to
  `promo_cut_pct`, never `discount_pct`. Probed 2026-12-26 and walled (do not bypass): LED
  `asset.led.go.th` (typed verification code on every result page), GSB `npa-assets`,
  Bangkok Bank, KBank, SCB, TTB, KKP, CIMB, LH, TISCO, SME D, Thai Credit — the module
  docstring has the details.

## 9. Rules that must not be broken

- **Do NOT use the owner's FazWaz credentials** (a login/password was leaked into an
  earlier transcript). Do not log into their account, and do not build **automated bulk
  seller messaging** — it's a ToS/PDPA/ban risk. Legitimate, individually-drafted offer
  letters are fine; spam is not.
- **Foreign ownership:** the buyer is not Thai and cannot hold Thai land personally.
  Any acquisition advice must be through a **compliant** structure (genuine
  non-nominee Thai company, registered long lease, BOI, or Thai-spouse) — never advise
  an illegal nominee arrangement, even though the app *hunts* sellers who used one.
- **Work on `main`** (or a feature branch merged into it).
- **Be frugal on GitHub** — don't open PRs unless asked; don't spam comments.

## 10. Standing open tasks (owner may pick any)

- Grade / view / title / fair-value read on the new distressed finds (e.g. the Phang
  Nga "urgent" palm plantation, though it's likely inland agricultural land).
- Draft the ฿95–105M serious offer (Thai + English) for the Khao Thong owner.
- Draw the access-road grade from the west to confirm entry gradient.
- Development pro-forma (single trophy villa vs. multi-villa) into the parcel detail.
- Fold DotProperty into a recurring refresh; add a dead-link checker.
- Save the surveyor RFQ into `docs/plans/` so it's linkable.

## 11. If you're the AI reading this

You can drive the whole project from the repo. To **refresh listings**, run §6. To
**work the live deal**, read `docs/saved_plots.json` and §7. To **change the app**,
edit `docs/index.html` (plain JS, no build). Always run `scripts/clean_listings.py`
before committing data, keep work on the one branch, and respect §9. When you finish a
change, commit + push and hand back the commit-pinned githack URL so the owner can open
the exact version.

### Run 42 — Japan development permits

The card and compare tray show a separate planning screen. It never changes forest gates, scores, sort order or the six verified requirements. This is not legal advice. Confirm current designations and the proposed development footprint with 北海道 or the relevant prefecture and municipality.

* **Heavy** means more than 5% of the outline intersects 農用地区域. The 5% threshold is for screening only. It has no legal effect. Even a smaller overlap can require 農振除外 under [農振法 art. 13](https://laws.e-gov.go.jp/law/344AC0000000058) and farmland conversion under [農地法 arts. 4–5](https://laws.e-gov.go.jp/law/327AC0000000229). Check exemptions and notification rules locally.
* **Standard** applies below or at 5% when either 農用地区域 exceeds 0.05% or 地域森林計画対象民有林 exceeds 1 ha. **Light** requires both at most 0.05% and at most 1 ha. The independent 林地開発許可 flag always uses forest-plan overlap >1 ha. [森林法 art. 10-2](https://laws.e-gov.go.jp/law/326AC1000000249) and the [Forestry Agency thresholds](https://www.rinya.maff.go.jp/j/tisan/tisan/con_4.html) concern actual development area. Solar and road rules differ. Overlap alone cannot establish permission or ownership.
* The permit check returns true / unknown (permit) / false for light / standard / heavy. “No farmland-zone base” accepts up to 0.05% overlap to tolerate small boundary slivers in the reference map. Keep the raw percentage and label positive slivers on the card. The tolerance never suppresses a forest flag. MAFF field area can differ from the legal designation. Neither absence establishes buildability.

Use [MLIT 国土数値情報](https://nlftp.mlit.go.jp/ksj/) archives for 01–07, 15 and 20. [A12-15 v3.2](https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-A12.html) layer 06 and [A13-15 v3.2](https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-A13.html) layer 09 are 2015 reference maps with variable survey dates and positional accuracy. [A09-18 v4.0](https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-A09.html) is the 2018 urban planning area proxy. Any positive overlap sets toshi. [A29-19 v2.1](https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-A29-v2_1.html) gives all intersecting 2019 use classes (A29_005). Null means no mapped class. [MAFF 筆ポリゴン](https://open.fude.maff.go.jp/) 2026 ArcGIS Online field boundaries are generalized. Use geometry only. The screen unions overlaps within each layer in a local equal-area projection, using published unions before source outlines. JGD2000 and JGD2011 geographic coordinates are treated as coincident at screening precision. RB-001 uses the existing 30 m run buffer only. Never infer a lot from a point.

Cache the ZIP names listed in `data/snowrecon_permits.json` under `A13_DIR` (default `/tmp/a13`). Download from `https://nlftp.mlit.go.jp/ksj/gml/data/{code}/{version}/{filename}` with e.g. code A12 and version A12-15. Keep all caches outside Git. Set `SNOWRECON_SCREEN_LOTS` to the screen replay directory of resolved geometry-only faces. After outlines, screen and resort-belt generation, run:

```sh
python3 scripts/snowrecon_permits.py
python3 scripts/snowrecon_merge.py
python3 scripts/check_snowrecon_polygons.py
python3 scripts/check_snowrecon_privacy.py
python3 scripts/check_snowrecon_fresh.py
python3 scripts/snowrecon_guard.py consistent
```

The first build queries MAFF by outline bounds and caches geometry under `maff2026/v2`. This cache excludes earlier responses that lacked checks for nested ArcGIS transfer limits. Compare `_sources` SHA-256 values on refresh. MAFF hashes the concatenation of bounds keys and binary geometry-file digests in sorted plot order. The 25 resolved screen candidates are included even though none is promoted. The other 15 have no resolved outline. Without the screen cache, the offline checker uses the pool area with a 2% allowance for face matching and projection differences. There is no north-scan inventory in this revision.

Spot checks use GSI seamless photography, MLIT A12 in amber and MAFF field geometry in cyan within the query bounds. [RB-002](img/snowrecon-permits/RB-002.jpg) has overlap along its southern edge, [FN-14](img/snowrecon-permits/FN-14.jpg) includes valley fields, and [N44-03](img/snowrecon-permits/N44-03.jpg) appears wooded with no mapped field overlap. Confirm boundaries locally.

## Run 55 — Hokkaido public land (municipality leads)

Open `#snowrecon-landsale` or **For sale (public)**. This information panel is independent of ranked decks. The weekly snapshot is `data/snowrecon_landsale.json`, mirrored verbatim under `docs/`. A check older than seven days is flagged. Auction leads disappear after the closing date in Japan. Planned sales have no confirmed opening, deadline or price and can be withdrawn.

**2026-12-26 source check**

- [北海道財務局 sales](https://lfb.mof.go.jp/hokkaido/kokuyuu/pagehkhp017000068.html) linked a closed round (acceptance ended December 11) and [upcoming lists](https://lfb.mof.go.jp/hokkaido/kokuyuu/yoteibukken/yoteibukken1_00008.html). Six in-scope regional PDFs yielded 62 numbered rows. The Hakodate list covers excluded Oshima and Hiyama. Tokachi listed none. Exclude Iwanai too.
- [国税庁 公売](https://www.koubai.nta.go.jp/auctionx/public/hp001.php) worked with www. The bare host failed DNS. The 北海道 keyword search returned six results, three for Sapporo bureau (04001). Two land-only lots were below 30,000 m². The other was a farm with buildings, outside the 土地 or 山林 filter. The structured results contain total land area. Count drift, including pagination, stops publication.
- [Kushiro planned list](https://lfb.mof.go.jp/hokkaido/content/honkyoku/022/kongonyusatsu_kushiro202612.pdf) has the only qualifying row, 鶴居村, 178,194.81 m². GSI returned a longer, different district name. No reliable center for the 1.5 km search, so no location, AMX selection, gate result, score or plot ID. Run 50 grid shares were unavailable on this base.
- Robots returned 404 at lfb.mof.go.jp, www.koubai.nta.go.jp and msearch.gsi.go.jp. Each run rechecks rules with an explicit SnowRecon user agent, waits at least two seconds between requests and rejects unexpected redirects. Never use Kenbiya (ClaudeBot excluded) or KSI (search paths excluded).

**Weekly manual refresh** from the repository root with requirements installed

```sh
python3 scripts/hokkaido_landsale_scrape.py &&
python3 scripts/snowrecon_landsale.py &&
python3 scripts/check_snowrecon_privacy.py &&
python3 scripts/check_snowrecon_fresh.py &&
python3 scripts/check_snowrecon_polygons.py &&
python3 scripts/snowrecon_guard.py consistent
```

Review the count changes and official links before committing both snapshot copies. A new open tender round, unrecognized municipality, changed table, or incomplete listing needs manual review. Keep the last successful snapshot when a check fails. No daily network dependency was added. For a future daily integration, use the existing guard save/verify/restore sequence around listing changes and stage the two snapshot files separately until validation passes. The listing guard does not restore these two files.

**Privacy and promotion** — Raw notices remain in memory or under /tmp only. Never persist names, addresses, parcel references or unfiltered text. Only the allowlisted snapshot goes through /tmp/hokkaido_landsale.json. District lookup is transient. For any future promotion, verify the official map or an exact GSI district and unique AMX parcel or adjacent union within 1.5 km and ±3% area. Run the existing parcel gates before adding geometry and replacing the no-marker check. Until then, even an exact district hit requires parcel review. Never substitute a town center.

## SnowRecon Run 61 · Hokkaido batch

Open `#snowrecon-hokkaido-batch` or `?plot=HB-001#snowrecon-hokkaido-batch`.
The handoff CSV links to main after merge. HB rows are unscored. The parcel
references come from the public 2026 map XML. No registry lookup is performed.
The two A13 exclusions are absolute. Municipal absence is the 道有林 test.
Neither mapped road proximity nor a shared forest edge grants access rights.

Run 61 reads the merged Run 59 v2 targets directly from
`data/snowrecon_scan_targets.json` at c1be57d3.
Its SHA-256 is `f71e7332fd68792a9009b01eaf6289c16aa8143b4d91b9a8e6ca1275754813de`.
Both passes cover 359 open, 81 open_except_parcels and 1,067 limit cells
in 20 towns. Unknown cells are excluded. The diagnostic counts first failures
on whole AMX islands across the two open buckets before splitting.
The diagnostic area share dissolves overlaps within an island. No-sample
islands are grouped with insufficient relief. The search uses whole public-plane
MOJ parcels intersecting a 1 km halo, including bases outside the original cell.
It checks the active floor at the actual base. 幌加内町 (01472) lacks a pinned
archive. AMX there is screening-only and cannot enter the CSV.

Use the Hokkaido N03, A13, A12, OSM and land-use source snapshots pinned by
the Japan products. Keep GSI and AMX caches outside the checkout. The full
search streams municipal archives into memory and can take several minutes.
The grid input digest excludes downstream HB cards to avoid a circular dependency.

```sh
python3 scripts/snowrecon_scan.py --targets data/snowrecon_scan_targets.json --open-kind open,open_except_parcels --mode parcel_first --dry-run
python3 scripts/snowrecon_batch.py --region hokkaido --prepare
python3 scripts/snowrecon_batch.py --region hokkaido --verify-xml
python3 scripts/snowrecon_merge.py
python3 scripts/snowrecon_guard.py consistent
```

Without `--prepare` the batch command replays the committed parcel cache,
recalculates routes, lift geometry and overlays, and rewrites the CSV.
Merge rebuilds the SnowRecon view through the shard writer. The polygon
checker replays the local sources when available. Refresh its offline
fingerprint only after the source checks and XML verification succeed.

Group all numbered surfaces by 所在 and 地番 within the pinned archive
before clipping or screening. Reject the entire lot for any A13 or A12
overlap. Neighbours need at least 10 m of shared edge or a positive gap
of at most 30 m covered by the mapped road or stream buffer. Screen out
double-mapped seams at the reported 0.01 m² precision. Parcel area_m2 and
assembly hectares are projected WGS84 UTM areas (EPSG:32654 for this batch),
not surveyed areas.

The first pass tests components and the second tests singles and adjacent
pairs where both contribute relief. Counts overlap. Of 6,243 components,
119 reached terrain screening and 13 passed the gates before deduplication
and seam and municipal checks. Six survived. Of 385 combinations, 34 passed
and eight more survived. The previous run published 1 + 12 on different
windows with sheet fragments. Prefer eligible reserved footprints, then
greater vertical and fewer lots. Keep the ID book append-only. It maps IDs
to hashes of municipal lot references. New identities sort by summit mesh,
area and hash. Keep retired HB-010 reserved. Only plot IDs go into the sent list.

### Follow-up before handoff

- HB-001, HB-003 and HB-008 are singles. The first two former pairs met at
  a point. Dropping 216-2 removes the 198 m² seam on HB-008. HB-004 now
  includes all sheets of both lots, giving 82.8789 ha.
- Treat HB-006 and HB-007 as one contiguous 61.48 ha holding for follow-up.
  Confirm title separately.
- Confirm the 国有林 boundary with the forest office for HB-011 (227-1,
  2.23 m) and before reconsidering former HB-010 (大江２丁目 688, 0.42 m).
  GSI DEM1A z17 covers all 360,807 in-lot pixel centres on 688. The range
  132.57–280.45 m gives 147.88 m relief. It is a near-miss only. The
  remaining metrics on that row are the initial DEM10B screen.

### Run 63 · Verify not-道有林

Open `#snowrecon-verify-doyu`. These HB IDs share the geometry and overlay
format with Run 61. The app and handoff use a separate `verify-doyu` lane.
Every site needs registry verification for **every** lot. None counts toward
All gates verified. The 26 December watcher reported DNS failure and no
successful DOP downloads. If a ZIP or polygon layer becomes available,
refresh the polygon evidence before another registry scan.

```sh
python3 scripts/snowrecon_batch.py --region hokkaido --doyu-mode verify --towns ニセコ町,倶知安町,蘭越町,真狩村,喜茂別町,京極町,黒松内町,寿都町
python3 scripts/snowrecon_batch.py --region hokkaido --verify-xml
python3 scripts/snowrecon_merge.py
python3 scripts/snowrecon_guard.py consistent
```

Run 59 v2 stops listed cells before terrain screening. Read the 926 active
floor passes with screen `doyu` from its opportunity grid. Apply the same
1 km search halo, whole-lot gates, active base floor and two searches as
Run 61. Check 10 m shared-edge connectivity before publication. Reject
DEM1A spans below 150 m. With partial coverage a span of at least 150 m
is a lower bound. Only confirmed missing coverage can leave this check
unavailable. The primary funnel counts components. The backup funnel
counts single lots and pairs after the relief prefilter. They can share
lots. Count `published` after exclusions and deduplication. The
`near_misses` list holds individual failures where measured, without
parcel references. Early return rejects appear only in the funnel.

Require at least 150 m of connected return on each complete 5 m and
10 m DEM1A grid. Only an incomplete resampled grid is exempt. Average
GSI z17 heights by pixel area on UTM grids aligned to the projected
origin. Use the same gradient and
four-neighbour 15–25° component calculation as the primary DEM. Compare
unrounded spans. Exclude interior intersections with mapped OSM pistes
or aerialways before final publication. A modelled view needs at least
15 m of bare-earth clearance to count toward the planner's view bonus.

HB-016 failed the 5 m return gate at 127.45 m. Its 10 m return is
177.84 m. Both grids are complete despite one missing native pixel.
The area is WGS84 UTM 54N (EPSG:32654) and includes a 161 m² sliver,
340-3. The larger lot alone also fails. The registry lane has no lookup sites.

Keep HB-016 through HB-020 reserved. The separate handoff exclusions
CSV records both return measurements and A10 constraints without lot
references. HB-019 intersects operating Niseko Moiwa pistes and lifts.
HB-018 is 1.1 m from the special zone of Niseko-Shakotan-Otaru Kaigan
Quasi-National Park. Both are in its A10 layer 11 ordinary zone.
After committing map assets, pin MAP_REV to that commit and regenerate
the CSV in a follow-up commit. The watcher digest, host and UTC check
time travel with the batch inputs and registry handoff rows.

The companion list in `data/snowrecon_batch.json` selects 45 existing
cards with both forest percentages zero and an unverified 道有林 basis.
Five other unverified records belong to Honshu. Only 24 outlines exactly match
their labelled parcel unions. RN-06 differs slightly and has its references
withheld. Legacy mapped references are for outline review only. They have no Run 63 XML certification.
Resolve incomplete or unconfirmed outlines before requesting a lookup.

Record a later registry decision in a separate reviewed change by ID.
Store only the verdict and `doyu_basis: "registry"`. A positive clearing
decision requires all constituent lots to be outside 道有林 and all other
checks to remain valid. Move a resolved site out of the pending lane
and update the validation rules and evidence together. Retain the ID.
Never commit names, registry extracts or personal details.

## Honshu v5 B · forest boundaries and winter farm use

**No new leads. Keep registry work on hold.** A13 08 remains binding. Both diagnostic lanes are pending acceptance. No change to the five-metre rule, P1, P2 or the snow floor. The G02-22 decision still blocks 平川市 小国和古婦沢 1-6. The registry CSV remains header-only.

- The evidence file covers 1,284 first-stop occurrences on 1,227 different lot sets. Repeated growth trials and corridor occurrences retain their own verdict. The 684 original pair stops, 225 uncapped stops, 317 growth trials and 20 original covers are joined by 38 additional covers from A's v5 snapshot. All have a first stop. The ledger retains all 1,348 earlier rows and alternatives. Its two historical 04324 rows are outside the eight prefectures and have null evidence.
- Of 654 national stops, 622 failed the 10 m separation test and 20 more failed the sliver test. Twelve met the mapped exception conditions. Five then hit farmland, four had no base and three lacked complete DEM coverage. None qualify. No policy override was applied.
- Of 630 farmland stops, 346 reached terrain testing. Forty lacked complete DEM coverage, 208 had the low point outside the permitted base and 82 failed snow. The rest stopped on steepness, P2, provisional DEM, relief or return. A12 06 is a planning zone. This diagnostic allows only winter passage across the lot, with no building, lift footing, clearing, conversion or base use. Confirm use rights and local requirements before any purchase or lease. Any base proposal remains excluded pending 農振除外 and 農地転用 review.
- A's pinned 5d243c7d output covers 515 corridors and 40 resorts. The 408 gaps split into 9 a, 334 b, 62 c and 3 d. None of the three no-sheet low points in 15210 and 15226 fell in mapped national forest. That result establishes neither title nor a base. A's one measured-stage row stopped at missing DEM.

**Reading the data.** Join each diagnostic's ordered lot_keys to lots in snowrecon_kokuyu2025.json. The flags use that same order. The tested_lane identifies the attempted exception. Only surviving keys can appear in the ledger's diagnostics lists. Both lists are empty. Farm and national exceptions cannot be combined. Both remain separate from live pass and discretion ranks. Reconsider packet policy only after acceptance, in order of pass, discretion, national exception and farm ski-over.

For each of 29 stop towns, select the 50 smallest SHA-256 fingerprints of numbered single lots. In Japan plane coordinates compare dissolved A13 08 boundaries with 2025 and A45-19. The lot_iou field uses summed lot intersections and unions and is null for an empty union. The iou field uses summed intersections and unions in 100 m radius windows centred on the A13 boundary nearest each sampled representative point. Offsets are directed distances from those anchors to each reference boundary. Large offsets may reflect coverage differences. They are not survey tolerances. 松本市 met the high-agreement guard (IoU ≥ 0.95 and p90 ≤ 10 m), so no exception is allowed there. Elsewhere require zero mapped 2025 overlap with 10 m clearance, no mapped contract flag, positive A13 overlap covering at most 2% of each affected lot with penetration strictly below town p90, and zero A45 overlap. Depth is an upper bound from inward buffering to 0.01 m precision. Decisions use unrounded values.

**Licence and limits.** 出典 [林野庁 国有林GISデータ 2025年度版](https://www.geospatial.jp/ckan/dataset/5eaf3f41-1a61-44b9-8155-fa46eb375a58), [PDL 1.0](https://www.digital.go.jp/resources/open_data/public_data_license_v1.0). SnowRecon processed these data independently. The Forestry Agency does not endorse these results. The terms and important information allow attributed adaptations. Publish only aggregate results and per-lot flags or distances from this source. No national polygons, compartment IDs or registry personal data. The specification encodes 官行造林地 in positions 11–14 of the 23-digit 小班 ID. No positive code was observed within 10 m. The supplied code table does not establish separate 部分林 status. All mapped national areas block, including mapped contract land. Unmapped contracts remain unresolved. These maps establish neither surveyed boundaries, access nor private title.

**Replay.** Use the #179 external ledger, MOJ and DEM caches with SNOWRECON_LEDGER_CACHE, SNOWRECON_MOJ_CACHE and SNOWRECON_DEM_CACHE. Set KOKUYU_CACHE to a separate private directory with the pinned archives, a p1 link to the snowbelt cache and A's pinned JSON as mojgaps.json. Source hashes, including the specification, code workbook, terms, important information, PDL, eight GIS ZIPs, eight A45 ZIPs, derived lot inputs, road extracts and terrain tiles, are in scripts/snowrecon_kokuyu2025_sources.json. Empty tile files record HTTP 404. Run python3 scripts/snowrecon_kokuyu2025.py with inventory, measure, terrain, verify, assemble and publish in sequence. Use fresh intermediate caches if inputs change. For cache-only publication use publish with the pinned public.json and mojgaps.json snapshots and the #179 publication cache. The live ledger and original packet are regression checked separately from the new evidence.

## G空間 reopening

Phase 0 is offline. The [AIGID notice](https://aigid.jp/2026/12/3563/) gives a planned
shutdown from 29 December 2026 00:00 through 3 January 2027 24:00 JST, with gradual
reopening. There have been no new probes or downloads in this phase.

Run `python3 scripts/snowrecon_honshu_reopen.py queue` from the checkout to regenerate
the queue, source hashes and public report. Use `check` for exact comparison and
`dry-run` on the pinned local caches for both DEM1A controls. The latter blocks outbound
connections. 月岡 and 須川 remain on hold. No ledger intake, Story or access changes
are due until there are new measured rows.

- The queue has 49 entries pointing to 29 municipality resources. Resource entries
  reference zero-based row positions. Fetch once per code, including every touching
  missing code. Four ZIPs have prior pins. Resolve the other 25 by catalogue search.
  A previous query or a shutdown notice cannot supply archive bytes. HON-018 remains
  excluded. Keep both local lot tables labelled Search area pending ≥99% numbered coverage.
- The census plan covers 20,974 belt, 36,515 AMX and 184 additional incomplete assemblies.
  Nagano accounts for 1,030 belt gaps. Iwate remains in the planned searches even
  with no current gaps. Retry GIS Gifu separately. No non-GSI surface can promote a site.
- The manual `probe` command permits one non-redirecting package search from
  3 January 2027 18:00 JST and at most once every six hours thereafter. Use one host.
  Attempts and responses are recorded under `~/.cache/snowrecon/honshu-reopen/probes.jsonl`.
  A valid CKAN search response with HTTP 200 ends probing. Carry that log into the
  Phase 1 report before fetching. No scheduler or fetch job is installed.
- After reopening, verify archive hashes and sizes, stop below 5.5 GiB before each
  archive, limit requests to one per second and preserve shared tiles. Record every
  unavailable or changed archive. Keep registry holds and require calibration before
  any alternate lidar screen. If still suspended on 5 January JST, retain Phase 0 alone.

## AMX snowbelt screen

The 2024-04-18 AMX screen prioritizes the 2026 MOJ replay. It cannot produce a
live plot. Read `snowrecon_honshu_amx_belt.json` for the municipality and window
funnels. The 145 unpinned snowbelt municipalities are separate from seven northern
window-only scopes. Count distinct mesh codes across towns for geographic totals.
A boundary mesh can appear in several towns. Window results refer to roots that
intersect the original 2 km polygon. HON-018 retains its status exclusion.

Each town with numbered records links to a gzip JSON file in
`snowrecon_honshu_amx_belt/`. The zero-based lot indexes in roots, neighbour edges
and assemblies refer to that town's lot table. Area is in square metres. Every
assembly carries its source vintage, municipality code and direct centroid
distances in the index's column order. Registry, resort affiliation and assessed
value remain unknown. No ownership grouping is inferred. Building counts and
mapped residential overlap are screening evidence only.

Use `ranked_additions` in the reopening queue to prioritize the next searches.
Keep the original resource pins. A window can require several archives.
The additional 1 m requests are counted separately under
`census.amx_belt_requests`. No full DEM1A means no terrain verdict. The two
Fukushima windows have unresolved 2025 national-forest coverage. The Gifu GIS
retry timed out on 31 December. No Gifu surface was downloaded.

The entry point is `python3 scripts/snowrecon_honshu_amx_belt.py` with one step
per process. Run `control` first. For acquisition on a fresh lane cache use
`towns`, `cells`, `layers`, `census`, `northern`, `akita`, then `measure`.
The road arrays are the pinned WKB exports of the existing scan road index on
Chubu and Tohoku. AMX reads are range-only. Use `publish` from the completed
measurement caches twice and compare the manifest, evidence and queue before
`cleanup`. Cleanup removes verified private terrain tiles except those under
screen survivors. The public `check` needs only the checkout. A fresh measurement
requires the source caches. Never replace unverified terrain with DEM5A.

No DEM1A-measured near miss reached discretion. The DEM5A interval from
140 m inclusive to 145 m exclusive remains unresolved for 532 roots and
5,643 assemblies. These counts describe different stages and can overlap.
See `census.amx_belt_unresolved` and the ranked queue for the 1 m follow-up.

## AMX screen · 山形市, Miyagi, Fukushima

Use `snowrecon_honshu_amx_south.json` for the town funnels, #398 window
cross-references and ranked 2026 replay requests. The reopening queue keeps
these in `south_additions` so prior queue positions and resource pins stay
stable. Deduplicate archive downloads by code. Each town's gzip evidence
uses local zero-based lot and assembly indexes. Areas are square metres.
A root and an assembly can cover the same land. Do not add their counts.

The screen uses A13 08 alone for the public boundary. All 2025 forest GIS
checks await reopening. A13 10 can support ski-through only. Any mapped ski
area, lift or piste overlap puts the lot on hold. Ownership, affiliation,
assessed value and registry status still need independent verification.
No result enters Plot Swipe, Story, access or a registry packet. Travel
distances use assembly centroids. A missing Morioka route retains its reason
and snap distance. The snow columns distinguish active v1 from planning v2.

Run `python3 scripts/snowrecon_honshu_amx_south.py` with each step in a new
process. Start with `control`, then `inputs`, `cells`, `layers`, `census`,
`measure`. Use `publish` twice from the completed cache, compare SHA-256
for all products, then run `check` and `cleanup`. Publication replays 月岡
and 須川. Cleanup keeps shared tiles and survivor coverage. Missing terrain
and DEM5A spans from 140 m inclusive to 145 m exclusive require follow-up.

## AMX near-miss resolution

Use `snowrecon_honshu_amx_nearmiss.json` for the 1 m follow-up to #539 and
#553. Keep the original band and deferral ledgers as historical evidence.
The reopening queue's `nearmiss_additions` links each municipality to the
new verdicts. It leaves the previous archive pins and positions intact.

Each fingerprint identifies a sorted set of AMX 2024 feature IDs, 地番区域
and 地番. Each link pairs a source kind with its original index. A root
index points to the source town's root and lot tables. The band and deferred
indexes point to its assembly array. The same assembly can arise from many
roots. Count it once in the distinct total. The per-pool counts overlap.

The 563 roots use the original two-ring beam. DEM5A orders the options.
Only complete DEM1A can give a terrain verdict. The coverage object records
area and missing area in square metres by tile, plus the area shares by
class. An assembly with both absent tiles and missing pixels is counted
under absent. Delta is DEM1A minus DEM5A. Disconnected stops use native
span with individual component spans recorded separately. Compare connected
relief on the 3 m grid. The largest gain in the published band was
9.677402633880206 m, above the earlier calibration sample maximum. This
sample does not establish a bound for other land.

佐渡市 index 30888 reached 152.7574026338802 m but its 162 cm snow reading
was marginal. 村上市 index 8614 reached 150.31354392505222 m but its return
p25 was at most 1.3001777167609134 m. Neither qualifies. The two Fukushima
towns still require the 2025 forest GIS check. Mapped resort overlap and
buildings are screening evidence. Affiliation and ownership remain unknown.

Use `python3 scripts/snowrecon_honshu_amx_nearmiss.py sweep` with the
original AMX inventories and measurement caches. It runs both controls,
expands the roots, runs the band first and resumes 村上市 before 佐渡市.
Run `publish` twice and compare hashes before `cleanup`. The checkout-only
`check` verifies the closed evidence. Cleanup removes verified private
terrain tiles only. No registry request or archive probe is part of this lane.
