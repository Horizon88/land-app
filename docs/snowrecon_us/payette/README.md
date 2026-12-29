# Payette north and the Cuddy Mountains

[Open Plot Swipe](index.html) · [Window fits](fits.json) · [Screening report](report.json) · [Card evidence](index.json)

**No passes or discretion awards.** Among 184 cards covering 58 distinct parcel keys, one assembly came close on capacity. The other 183 cards failed. There are zero unverified cards and zero distinct passing sites. A missing floor leaves that gate unknown. An independently failed gate can still rule out a plot.

## Closest assembly

[Valley County, 44.2530632324253, −116.06239755142833](index.html#PAY-RP11N03E260006-RP11N03E267805-RP11N03E350605?layers=slope) combines RP11N03E260006, RP11N03E267805 and RP11N03E350605. Together they cover 358.336996919644 acres. The only miss was the four-rider capacity of **2.3691572716687124 days** against a three-day minimum.

| Measure | Evidence |
|---|---|
| Total relief | 449.0452880859375 m |
| Snow line and standard error | 1750.9840917678932 ± 25.48081338385556 m |
| Supported vertical | 171.06876467741927 m |
| 15–25° return | 158.92098298575138 m |
| Sustained steep terrain | No |
| Transport | Cat and tracked routes feasible. T-bar screen failed |
| Road proximity | TIGER road intersects the footprint. ID-55 is 395.69564615266125 m away |
| Public fee land | Within 50 m, with 0 m of coincident boundary |

## Where the search stopped

| Window | Records | Screened | Public | Prior | Private candidates | Assemblies | ≥150 m above floor, singles + assemblies | Routed | Cards |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Crouch | 1,001 | 832 | 103 | 0 | 729 | 7,283 | 2 + 11 | 13 | 13 |
| Crouch East | 716 | 571 | 34 | 1 | 536 | 6,207 | 0 + 0 | 0 | 1 |
| Smiths Ferry | 4,218 | 3,924 | 158 | 57 | 3,709 | 12,398 | 0 + 0 | 0 | 1 |
| Cascade West | 44 | 32 | 30 | 0 | 2 | 1 | 0 + 0 | 0 | 0 |
| West Mountain West | 132 | 4 | 2 | 0 | 2 | 1 | 0 + 0 | 0 | 0 |
| Cuddy North | 210 | 140 | 134 | 0 | 6 | 11 | 0 + 0 | 10 | 10 |
| Cuddy South | 921 | 551 | 176 | 0 | 375 | 1,288 | 0 + 0 | 159 | 159 |
| Total | 7,242 | 6,054 | 637 | 58 | 5,359 | 27,189 | 2 + 11 | 182 | 184 |

Records count envelope hits, which can repeat at window edges. Screening requires a unique key within the query and a valid single polygon with its centroid in the window. In West Mountain West, most Valley records intersected only the edge. No tribal exclusions or county mismatches occurred.

Of 32,548 options, 30,774 fell short on raw relief, 1,554 on supported vertical, 12 on road distance, 174 on return, seven on steepness and one on capacity. Another 26 had no usable DEM sample. Each option counts once at the first exclusion. The public deck includes all normally routed options plus two failed examples from Crouch East and Smiths Ferry. These illustrate the best supported vertical in windows where relief cleared the prefilter but no option reached routing. Tier counts describe displayed cards. Pass sites collapse overlapping parcel sets transitively.

Both Cuddy centres have qualifying fits. At the option centroids, 181 Cuddy fits were weak. Twelve of those options failed on road access and the other 169 failed on return or steepness. The three cards with small relief misses show the full measurement and shortfall. Each also failed its return.

## Coverage and sources

* The [fit table](https://github.com/Horizon88/land-app/blob/70b92bdf/docs/snowrecon_us/payette/fits.json) preceded acquisition. All seven windows use the 60 km model. The study polygons exclude previous Wyoming/Boise, Wave 2 and Valley windows and stay south of Clearwater. Smiths Ferry has two cutouts for ORID-001 and ORID-013. Any parcel with positive-area overlap against **any** ORID outline is dropped in full. The screen also excludes existing Western parcel keys. The ORID cards have no separate cadastral key field, so their polygons are essential.
* [Idaho statewide layer 7](https://services1.arcgis.com/CNPdEkvnGl65jCX8/arcgis/rest/services/Public_Idaho_Parcels_/FeatureServer/7) supplies PARCEL_ID, County, FIPS, ASR_ACRES, PUBLIC_STD, ASR_CATS and geometry. County-filtered pages are ordered and checked against count-only queries. Areas on cards are calculated from UTM 11N geometry. The two Crouch windows and Smiths Ferry returned Valley parcels. Cascade West returned Washington parcels. The Boise and Gem queries returned zero. County codes and centroids were checked against TIGER 2025. West Mountain West is Valley only and Cuddy is Washington only. Adams was excluded.
* Public-status fields were blank, so the private classification is a screening proxy. The screen excludes all interior overlap with non-private [PAD-US 4.0 Idaho fee land](https://www.sciencebase.gov/catalog/item/652d4f80d34e44db0e2ee45c) and any intersection with TIGER 2025 AIANNH areas. Title and availability remain unverified. Of the displayed cards, 144 are within 50 m of public land. None shared 75% of the dissolved perimeter with mapped public fee land. Exact coincident segments count once. Independent boundary surveys can leave tiny gaps.
* The Boise method tests singles and all connected pairs and triples with at least 50 m shared per connection. USGS 3DEP 1/3 arc-second tiles are projected to 10 m cells. Candidate plots are refitted at their own centroids. The shared evaluator applies the 5 m rule only to a single eligible miss with every other gate verified. The card's raw values drive decisions. Route and transport measurements use the full footprint. Capacity uses skiable area above the fitted line.
* Road distance uses TIGER 2025 classes S1100, S1200 and S1400. ID-55 appears as State Hwy 55, S1200. Its separate distance is shown only where that route appears in the buffered local roads. Winter access remains unknown. Proximity grants no access rights.

## Reproduction

Keep the source snapshots under `~/.cache/snowrecon/us/payette` and the shared station cache. Run from the repository root and publish fits before parcel acquisition.

```sh
python scripts/snowrecon_payette.py fits
python scripts/snowrecon_payette.py build
python scripts/snowrecon_payette.py check
python -m pytest -q tests/test_snowrecon_payette.py
```
