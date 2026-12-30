# Idaho county forest edges, 30 December 2026

[Open the Benewah card in Plot Swipe](../../../index.html?plot=FSE-291-ID-49468D04D3066FF9#snowrecon-fs-edge). The county search adds ten distinct sites and **zero passes**. None of the earlier forest-edge cards changed.

| County | Parcel IDs | Vertical above R0 floor (m) | 15–25° return (m) | Outcome |
|---|---|---:|---:|---|
| Benewah | RP46N01E044800 | 285.84621307759176 | 149.01953125 | Discretion, 0.98046875 m short |
| Boundary | RP63N03W030001A + RP63N03W100010A | 526.2141941910936 | 150.2996826171875 | Steep terrain review |
| Boundary | RP62N02W270000A | 491.033935546875 | 201.8746337890625 | Steep terrain review |

Each row above has its own 1 m lidar measurement. Both Boundary sites incur the 20-point penalty. Their longest steep runs measure 187.66904755831214 m and 117.85281374238575 m respectively. Both cat routes and both returns avoid steep cells. Benewah reaches a mapped road cell and has 5.060056911870985 days of capacity. A mapped road does not establish legal access or winter service. The [diligence handoff](handoff_dd.json) includes public checks and the remaining unknowns.

Six more sites fall short on capacity at 10 m. Clearwater's RP37N06E281200 + RP37N06E290001 is pending because its required grid lacks 339,439 cells. All seven overlapping layouts there remain in the [retry list](plan.json).

## Coverage and exclusions

The [report](report.json) ties the 32 empty windows in the [original Idaho ledger](../id.ledger.json.gz) to county services. Of 46 county intersections, 31 could be queried. All 50 batches matched the ID counts. The 24 screened cells include mixed coverage where only some counties had data. The seven wholly restricted cells are 110, 111, 125–127, 161 and 162. Cell 66 lacks an open layer. The county breakdown retains Custer and Lemhi restrictions and the Twin Falls, Butte, Bonneville and Caribou gaps from the prior source inventory. Bear Lake's statewide layer returned zero. No geometry was inferred for missing records.

The [ledger](ledger.json.gz) contains 7,402 parcel appearances with 7,117 distinct usable county and ID combinations. It records 72 missing or unsuitable identifiers, including all 27 Idaho County records. The 98 high-corner appearances represent 97 distinct IDs. Seven of 73 blocks extend outside their starting cell. The search compares recorded names only in memory. A match does not prove title. All high corners had a comparison field. Where only contiguity was available, the shared builder withheld any public overlap pending private-class verification. It removed eligible boundary strips before measuring routes.

The 866 layouts include 320 prior variants, 497 failures, 28 discretion layouts, 12 capacity near misses, seven pending and two steep reviews. Shared lots collapse transitively into sites. A single Benewah site accounts for all 28 discretion layouts. The shared lidar meter recorded 646,454,928 bytes against 2 GiB. It measured 443 layouts on the shared 3 m grid from USGS 1 m products. No missing heights were filled.

## Replay

Use a new empty ID_EDGE_WORK directory, the shared forest-edge dependencies, cached PAD-US Idaho and TIGER boundaries, and pinned travel inputs. From the repository root run the following commands. The two numeric arguments select worker zero of one. Use separate processes for each stage. The second round expands up to five lots where smaller options did not hold on lidar.

```sh
run_id_edge() { python scripts/snowrecon_fs_edge_id_counties.py "$@"; }
for step in inventory fetch land ground rings ground; do run_id_edge "$step" || exit 1; done
for stage in routes expand; do
  run_id_edge "$stage" 0 1 || exit 1
  run_id_edge known && run_id_edge lidar && run_id_edge process 0 1 && run_id_edge gaps || exit 1
done
run_id_edge publish && node scripts/research_inventory.cjs --tabs
```

The county adapter imports the unmodified shared engine. The digest and original Idaho products are pinned by the offline tests. Query URLs and field names are in the report. Public services and coverage can change.

## Follow-up on 30 December 2026

The [follow-up evidence](../../../../data/snowrecon_us_id_counties_follow.json) retains all ten published tiers. The seven near or discretion sites have 37 adjoining-lot relationships. County geometry and in-memory comparisons confirmed eight matches. The table for each site includes the tested connected layouts and exact margins. No addition produced a pass. The Clearwater retry still lacks 339,439 cells.

The 27 previously unchecked layouts with only a steep miss comprise 26 Benewah configurations and one Shoshone variant of an existing northern Idaho site. Each now has its own 1 m measurement. In the original ledger, a check made only at 10 m is now labelled `not_checked_10m`. The recheck table carries the subsequent measurements separately.

The priority five-lot configuration is RP46N01E044800 + RP46N01E051800 + RP46N01E074600 + RP46N01E082400 + RP46N01W121200. The 10 m screen gave 862.5516464249586 m total relief, 285.6053744593271 m above the snow floor and 281.17173920496384 m return. Lidar gave 864.0482177734375 m relief, 285.84596893696676 m above the floor, 6.486697372500666 days of capacity and a 149.0194091796875 m return. Both the default and alternative searches found zero steep-cell contacts for cat and return. The alternative search removes steep cells and corner crossings and restricts descents to the summit's reachable component.

The shared route validator requires 150 m for its steep exception. Its strict result remains in `tier`. The separate `proposed_tier` applies the standing five-metre discretion rule to the single return miss when both routes are clear, with the 20-point steep warning retained. All 26 Benewah layouts remain short by 0.9805908203125 m. The known Shoshone variant reaches 150.9814453125 m and merits steep review only. Its lots overlap the northern Idaho claim, so it adds no card.

The published single-lot Benewah result reproduced exactly at 149.01953125 m using the original tile windows. A separate single-lot crop measured 149.0269775390625 m. The resampling extent changes the last digits. Both results are recorded. The routes table shares identical geometry by digest. Each layout keeps its own gates and both path-hit counts.

The five diligence checks found no listing matches and 0% mapped PAD-US easement overlap. Neither establishes availability or clear title. USFS project pages returned HTTP 403. Idaho exchange and deed restrictions remain unverified. Two segments with a populated county plow field intersect the two-lot Boundary site. No full winter approach was verified.

To replay, set ID_FOLLOW_WORK to a fresh scratch directory and run the stages below with the shared GIS dependencies. The shared register accepts a complete layout only when every lot is free. The claim stage temporarily reserves eligible lidar attempts. Publication removes pending reservations and indexes only measured layouts. All measured layouts here overlap #366 or the northern Idaho audit, so the follow-up retains their evidence without adding registry entries.

```sh
for stage in claim geometry acquire retry run regression neighbors diligence boundary publish; do
  python scripts/snowrecon_id_counties_follow.py "$stage" || exit 1
done
```

## Five-lot Benewah and Boundary due diligence

[Three site records](../../../../data/snowrecon_us_benewah_dd.json) include queries, source dates, nearest points and recorded type only. The five-lot alternative has its own Getting there distances on the single-lot card. Its origin is the assembled polygon centroid. Boundary uses the existing card centroids. All seven destination categories use the [shared sources](../../../snowrecon_access.md). No tier, score or parcel selection changed.

**Benewah** — The five-lot assembly is classified as timber or resource company. BLM MLRS Acquisitions feature 52895 has material overlap only on RP46N01E044800 (1,001,657.72 m²). RP46N01E051800 has only a boundary sliver of 0.007163175235991719 m². Their combined overlap rounds to 1,001,657.73 m². A Public Land Administration Act record intersects RP46N01E074600 by 1.22 m². The per-lot calculations use original county boundaries in EPSG:5070 before any terrain exclusions. MLRS maps legal descriptions. These areas cannot establish an alignment, road width, beneficiary, public right of passage or exchange. Obtain the agreement, exhibits, amendments and chain of title. Confirm permitted users, gates, maintenance obligations and whether winter recreation traffic is allowed. The closest [ITD winter reporting](https://gisp.itd.idaho.gov/server/rest/services/GDWarehouse/RoadNetwork_Other/FeatureServer/7) segment is SH-3, 10.03 km away. Verified plow distance is unknown. Request the applicable road district's route and turnaround map.

**Boundary** — The two-lot site is classified as company or LLC. The one-lot site's recorded type is unresolved and needs county classification confirmation. The [county road layer](https://services5.arcgis.com/ZopoLvPkBp5W7W8U/arcgis/rest/services/1_publishToArcGisOnline_author_roads/FeatureServer/2) contains space-only plow values. The previous non-null screen counted two segments at the two-lot site. Restricting the query to assignments 1–7 and the two interagency agreements puts the closest assigned segments 16.35 km away (two lots, area 3) and 11.29 km away (one lot, area 6). The [county winter policy](https://boundarycountyid.org/departments/road-bridge/road-bridge-winter-operations/) describes storm response across seven areas. Ask Road & Bridge for current termini and verify any intervening private maintenance agreements. Distances are straight-line minima from site edge to mapped centerline in UTM 11N, within a 30 km expanded envelope. No through-route or travel time is implied.

**All three** — The [NCED polygon view](https://services.arcgis.com/P3ePLMYs2RVChkJx/arcgis/rest/services/nced_DO_NOT_DELETE_240308_view/FeatureServer/0) and PAD-US 4.0 both show zero conservation easement overlap. This cannot rule out unrecorded or unmapped interests. No BLM acquisition polygons intersect the Boundary parcels. The prior Federal Register search since 2023 had no matching notices. USFS project pages and Idaho exchange notices were unavailable. Obtain federal and state land-status files and county title reports with all exceptions, including restrictive covenants, reservations and recorded easements. The pinned Plot Swipe inventory had no parcel-token or point matches. Confirm availability through current MLS and broker inventory. Sale status, exchange history, deed restrictions and winter access remain unknown.

Replay after the follow-up stage with the shared Idaho terrain masks and verified access source directory. Use an external scratch directory.

```sh
python scripts/snowrecon_benewah_dd.py "$SCRATCH" "$ACCESS_SOURCES"
```
