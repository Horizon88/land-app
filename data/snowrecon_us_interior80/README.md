# Interior Wyoming and the 38 remaining Northwest cores

[Phone review](../../docs/snowrecon_us/interior80/index.html) · 31 December 2026

## Carbon County needs easement review

Two layouts clear the terrain gates on native USGS South Central Wyoming 1 m elevation. Both use the same **172.336669921875 m return**. PAD-US 4.0 and NCED cover the entire mapped descent, 513.6852897480994 m along the projected polyline. Neither source establishes which activities the recorded instrument permits. Resort and club affiliation also remains unresolved. **Neither layout is a lead.** The single lot uses less land for the same return. The pair adds modeled capacity.

| Parcel set | Vertical above floor (m) | Days | Over 35° | PAD-US easement (m²) | NCED (m²) |
|---|---:|---:|---:|---:|---:|
| 19820210000500 | 208.81206801125154 | 7.342550917167914 | 0.800633810438594% | 9268075.224631825 | 9252046.074716004 |
| plus 19821140000800 | 214.29180433937654 | 9.725007330385463 | 0.8925133681296122% | 9301542.476985332 | 9283798.90484981 |

Both have six GHCN stations, r² 0.8006402793054568 and a 2538.4987230043735 m floor. Cat and descent routes avoid sustained steep cells. Longest steep section 57 m, potential avalanche exposure above the return 669 m². Road gap is 0 m on TIGER. Winter maintenance, legal access, deed terms, exchange history, subdivision status and improvements remain unknown. Parcel class is ranch entity. Neither lot triggers the $1M actual-value flag. The BLM acquisition layer intersected 0 m². No repository listing point was within 250 m. Sale status is unknown.

The [land ledger](land.json) includes seven travel distances per footprint, exact individual lot overlaps, survey lines, easement coverage and public source URLs. Map shapes are simplified by 3 m for display. Intersections use unsimplified geometry in EPSG:5070. The [native ledger](native.json) distinguishes the terrain assessment from the final M1-on decision. Each route and 5 m footprint buffer had full native coverage. TNM also lists overlapping vintages on the north Carbon tile. Both seam tiles came from the same South Central 2020 project. No state substitute was used.

## Scope and counts

The 38 partial cores from #587 are Washington-side seams of the earlier EOR/Cascades survey. The [5 km apron reread](seams.json) kept all 3,541 terminals unchanged. All 38 are partial with 25,472,135 missing core cells and no new corridors. No inference about terrain in those gaps. [Harney](../snowrecon_us_ranges79/harney.json) retains 294 no_R0_floor outcomes with n = 2, r² = 1.

| WY scheduling group | S2–3 kept | Parcel lookups by route | Distinct anchors | Private edge lots retained | Layouts within boundary limit | Native 1 m |
|---|---:|---:|---:|---:|---:|---:|
| Bighorn | 568 | 0 | 0 | 0 | 0 | 0 |
| Wind River | 3,041 | 356 | 3 | 0 | 0 | 0 |
| Absaroka | 20,806 | 681 | 22 | 0 | 0 | 0 |
| Medicine Bow / Snowy | 1,014 | 217 | 42 | 12 | 15 | 10 |
| Wyoming / Salt River | 4,726 | 2 | 2 | 0 | 0 | 0 |

* [Schedule](schedule.json) and [coverage](coverage.json) cover 493 full 12 km cores intersecting Wyoming within 12 km of the #549 forest polygons. GNIS range points nearest core centers label work groups, not surveyed range boundaries. Teton and Lincoln cores wholly inside #591 were skipped. Mixed cores retain 3,506 terminals in that prior scope as citations. This is a bounded search and leaves unscheduled land open.
* [All 30,155 paths](paths.jsonl.gz) retain the 10 m raster indices in an 1800 × 1800 window with 3 km aprons. Reconstruct with the script's route function. S1 supplies hints only. S2 keeps by the calibrated p90 and ranks by the median. S3 requires 50 m upper terrain and 150 m high-point clearance over the provisional floor. 4,013 bottoms below the provisional floor survived. The 10 m results only rank terrain.
* #568 accounts for 100 earlier parcel checks. PAD-US covers 25,164 complete lines. A further 129 have a public base and less than half outside public polygons. Of 1,256 remaining routes, 30 lack parcel geometry and remain unresolved. 1,226 made contact. A parcel must contain the bottom or half the line. TIGER 2025 Wind River reservation intersections are explicit, with no assumption about title.
* Wyoming Parcels for 2026 supplied 69 anchors. Two overlap mapped operating terrain, 19 lack verified ownership and 36 exceed the boundary rule. For the other 12, the same agency must be within 5 m in both PAD-US and BLM SMA (USFS, BLM or state board/state). Depth and width must each be ≤5 m per source per lot. Public overlaps are cut before fitting. The 48 named nonexcluded anchors have adjoining-lot checks. A held root stops expansion. Local block tokens have meaning only within their own ring. Connected same-record combinations up to five lots retain the singleton. No owner or mailing attributes are exported.
* Of 27 distinct layouts, 12 have boundary holds. Five have n = 5, r² = 0.7969245888625947. These are floor near misses, never candidates. Eight native measurements fail and two require review. [Summary](summary.json) includes 51 earlier floor near misses and 21 WY fit records across whole lots, remainders and layouts. These are fit counts, not distinct sites.
* [Rule 10](references.json) uses the pinned OpenSkiMap operating inventory, runs and lifts, five local facility checks, and IRS Wyoming exempt categories. No confirmed operator links resulted from the five samples. Meadowlark had no intersecting sample. Lack of a match cannot clear affiliation. County zoning is incomplete. ArcGIS search found no Albany County zoning service. Carbon envelope queries returned codes only for 19810910002400. Empty results stay unknown. Four earlier #549 operating or near-operating exclusions remain blocked. The two new overlap exclusions sort last.

## Replay

Use the existing GIS environment, #587 window cache and shared #549, #574 and #578 inputs. Set WINDOWS76_WORK=/tmp/sr80a and INLAND_WORK=/tmp/sr71. Ensure the imported search module matches 0105f9648868dce15ed3caf315d675a05dd22e5d. Run scripts/snowrecon_interior80.py in stages, in order.

1. controls, seams, close
2. sources, plan, run
3. shortlist, parcels, details, rings
4. evidence, zoning, zone_checks, catalog, native, handoff, publish

The [meter](meter.json) tracks individual acquisitions, including failed attempts and repeated reference checks. Runs are separately limited to 2 GiB. The largest used 532,432,131 bytes. Minimum observed free space was 9,399,869,440 bytes. Only local scratch rasters are disposable. No scoring, tier, claim or shared module changes.
