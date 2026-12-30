# Sweet Grass · three-lot terrain review

The original base remains the sole R0 pass here. The new Plot Swipe card MT-4794AFC2C63919B1 is a separate **steep terrain review**. It includes the same base, north and west. It adds zero pass sites. All four combinations clear every gate except sustained steep terrain.

## Land checks

* **Owner type** — Private. The Montana DNRC cadastral grouped count shows the same recorded owner across all five lots. Only the boolean result is retained.
* **Land exchange** — [USFS Custer Gallatin project 56687, South Crazy Mountains Land Exchange](https://www.fs.usda.gov/project/?project=56687). The SnowRecon supervisor supplied the project reference and decision date of 30 April 2021. The project page returned HTTP 403 during this check. The reported January 2022 closing and transfer of the base lot remain unverified.
* **Deed limits** — The supervisor reported a conservation easement barring commercial development except for one recreation cabin and a 1.03-acre no-disturbance reservation. The easement terms, recording and reservation footprint are unverified. No permission to build or operate is assumed.
* **Easement map** — On 30 December 2026 the [Montana statewide conservation easement layer](https://gisservice.mt.gov/arcgis/rest/services/msdi_cadastral_map_v1/MapServer/0) and [Montana Land Reliance public layer](https://services3.arcgis.com/mtA9zsG1MSKLQNza/arcgis/rest/services/MLR_CE_Property_Boundaries_view/FeatureServer/0) each returned zero intersections with the five-lot bounding box. The separate [PAD-US 4.1 layer](https://services.arcgis.com/v01gqwM5QqNysAAi/arcgis/rest/services/Manager_Name_PADUS/FeatureServer/0) maps a federal historic or cultural easement overlapping 4,051.52 m² on the base. Its relationship to the reported reservation remains unknown.
* **Winter road access** — Unknown.
* **Sale status** — Unknown.

## What the routes show

The three lots cover 774.94 ha. Of the terrain after boundary clipping, 50.33% measures 25° to below 35° and 11.13% measures at least 35°. North contains the longest sustained run. The raw R0 steep indicator is 1 against a limit of 0. Base plus west alone reaches 100.97 m against 100 m. The vertical discretion allowance does not apply to steep runs.

* Violet dots mark the 1,233.26 m cat ascent (maximum 24.99°) to the start of the teal north-to-base return. This 1,345.68 m return drops 482.558837890625 m. The summit cat line in blue shares the low endpoint only.
* The separate yellow west-to-base descent drops 179.22802734375 m over 499.01 m. Pink marks 936 m² of steep terrain draining onto that line from up to 363.63 m higher.
* Neither cat path, the return nor the west descent touches a cell in a >35° D8 run of at least 100 m. No steep cells drain onto the north return in the sampled window. This terrain exposure check follows local steepest descent only. It cannot capture all avalanche paths or assess snow stability. No avalanche forecast or operational clearance is implied.

## Nine screens

The common R0 floor is 2236.420707153126 m. Minimum relief, above-floor vertical and return drop are each 150 m. Maximum road gap is 1,000 m. Capacity is modeled days without refill for four riders, with a three-day minimum. All nine have a modeled cat route. All except east also have a tracked route. None clears the straight T-bar check. The [measurement file](sweetgrass.json) includes all gate values, thresholds and signed margins, grade profiles, line coordinates and parcel geometry.

|Lots|Relief m|Above floor m|15–25° drop m|Road m|Days|Longest >35° m|Misses by magnitude (m unless days)|
|---|---:|---:|---:|---:|---:|---:|---|
|base|501.381591796875|417.22528894062407|442.446533203125|749.4475746309023|4.688072723075383|76.36753236814714|none|
|north|707.2158203125|707.2158203125|134.62744140625|959.7076242425372|2.6283995639039133|212.82337649086293|steep 112.82337649086293, intermediate 15.37255859375, capacity 0.3716004360960867|
|west|563.60107421875|563.60107421875|149.034912109375|2357.388259445807|4.360251043214293|100.97056274847714|road 1357.388259445807, steep 0.9705627484771355, intermediate 0.965087890625|
|east|457.328369140625|179.54853112812407|140.16259765625|0.0|1.4595756675960279|57.21320343559642|intermediate 9.83740234375, capacity 1.5404243324039721|
|south|411.705078125|91.04438073749907|129.502685546875|971.9503018890418|1.5460823023865558|27.213203435596427|floor 58.95561926250093, intermediate 20.497314453125, capacity 1.4539176976134442|
|base-north|888.561767578125|804.4054647218741|482.558837890625|749.4475746309023|4.742419609834572|212.82337649086293|steep 112.82337649086293|
|base-west|668.783935546875|584.6276326906241|442.446533203125|749.4475746309023|7.549120878818094|100.97056274847714|steep 0.9705627484771355|
|base-north-west|888.561767578125|804.4054647218741|482.558837890625|749.4475746309023|7.797399069314837|212.82337649086293|steep 112.82337649086293|
|base-north-west-east-south|1125.066162109375|804.4054647218741|482.558837890625|0.0|8.298174848003121|212.82337649086293|steep 112.82337649086293|

## Land and access

The DNRC five-lot same-private check returned true. PAD-US boundary width is the deepest inward reach from the cadastral edge. Each strip reaches less than 5 m and was subtracted before routing. USFS contacts use adjacent majority-USFS parcels and BLM section identifiers. An asterisk marks corner contact only. Wilderness and tribal intersections were absent. Roadless inventory overlaps are screening flags. Winter access is unknown. The nearest mapped MDT winter service is more than 18 km away even for all five. A zero TIGER road gap establishes geometric contact only.

|Lot|Parcel|PAD-US area m²|Width m|Deepest lat, lon|Roadless m²|USFS contacts|
|---|---|---:|---:|---|---:|---|
|base|40111708101010000|0.09637903318585254|0.18199077210204767|45.94363116000028, -110.27218067057333|2543076.945566264|2N 12E §04∗, 2N 12E §06∗|
|north|40111705101010000|1287.9126451075294|0.5368180200691125|45.95445434350844, -110.27216735091115|47133.81982512575|3N 12E §31∗, 3N 12E §32, 3N 12E §33∗, 2N 12E §04, 2N 12E §06|
|west|40111707101010000|70.09749425179768|0.17826557385708822|45.943631153582686, -110.27218988966901|7159.467035598478|2N 11E §01∗, 2N 12E §06|
|east|40111709101010000|236.99767423589333|0.18139443839956876|45.943725089732574, -110.23064441867855|3196.4458638919405|2N 12E §10, 2N 12E §04|
|south|40111717101010000|0|0|—|0.0|none|

## Original coverage and method

North's centroid fell outside the crazy-south window. West and east exceeded the former 5 m² public overlap limit. South had only 88.95 m above floor and 1.58 days in the original 10 m screen. Each combination exceeds the original 200 ha assembly cap.

The independent 5 m whole-lot check gives north 2333.90–3040.49 m with 26.89% at least 35°, and west 2258.02–2820.74 m with 3.78% at least 35°. The preliminary steep-area estimates did not reproduce.

Run `python scripts/snowrecon_sweetgrass.py` with the central Montana source cache. The #302 method uses windowed USGS 1 m lidar on a 3 m UTM 12N grid. The audit retains the original floor and capacity model. The separate loop uses the same 25° ascent limit with sustained cells masked. The return maximizes uninterrupted 15–25° vertical before minimizing distance. The context query extends 3.3 km beyond the five-lot envelope. Source URLs, window metadata and overlap shapes are in the measurement file.

## Sweet Grass follow-up · 30 December 2026

[Full lot ledger, lidar measurements, approach segments and dated sources](close.json) · [Road inquiry](../../snowrecon_records_requests/sweet_grass_roads.md) · [Recorder inquiry](../../snowrecon_records_requests/sweet_grass_recorder.md). Both inquiries are unsent.

**Recommended road layout — Base + East.** These two same-owner lots clear every R0 gate with a 0 m mapped road gap, 442.446533203125 m return, 5.316185817208832 days of capacity and a 76.36753236814714 m longest steep run. Base + East + South clears R0 with 5.65356255232333 days of capacity and the same return and road gap.

**Steep terrain review — Base + North + East.** This alternative has a 0 m mapped road gap, 482.558837890625 m return, 804.4054647218741 m above the floor and 5.068206391103926 days of capacity. The 212.82337649086293 m steep run exceeds the 100 m limit. Both the cat loop and return avoid sustained steep cells. No sale, legal access, winter passability or development right is confirmed. Resort and club ownership screening is pending in its separate lane.

The DNRC query checked all adjoining parcels including corners and gaps within 5 m. The same recorded group covers five lots. Only the class and equality result leave memory. Of the 12 neighbours, East and South are in that group. All 28 combinations of up to five lots containing a benchmark lot were measured. Ten lack a shared edge connecting every lot. The comparison ranks connected layouts of at most three lots with clear loops and no other misses by full R0 clearance first, then mapped road contact, fewer lots, smaller road gap and longer return. The 5 m vertical rule cannot overcome the West lot's road miss. Sustained runs remain visible even when the routes avoid them. The 1 m USGS COGs use the existing 3 m analysis grid, excluding the narrow public strips. No new passes or vote keys were created.

**Access.** This follows the original mapped approach, including the 749.4475746309023 m off-road gap. The East comparison starts at the same road point within that lot. Neither is a verified driveway. The route review uses 12 m centerline corridors and Montana parcel classes. A taxable parcel under a road does not prove the road is private. The [county](https://sgcountymt.gov/government-departments/other-departments/road-and-bridge/) publishes general maintenance classes. No authoritative crosswalk to dispatch road classes or plowing guarantee was found. USFS road and MVUM requests timed out. No MLRS right-of-way or acquisition case was found in the crossing sections. Only the terminal MDT segment has verified winter service designation.

**Title.** The [GLO record](https://glorecords.blm.gov/s/advanced-search#/searchresults?documentid=14564270210777226630) identifies a Forest Service exchange patent for section 8 signed 16 November 2021. Its federal reservation flag is yes and mineral reservation flag is no. The other four dominant section queries returned no patents. Search links are in the ledger. The GLO finding does not establish a January 2022 closing or the reported restrictions. The USFS project page and SOPA returned HTTP 403. Montana's exchange notices returned no matching project. South has an authorized oil and gas lease map overlap. No active federal cases were mapped within 1 km of the benchmark in the pinned mineral review.

**Easements.** The two statewide queries found no conservation easement within 1 km. The archived NCED map showed no feature in that window, with visible features in a wider control. Its direct feature queries returned ArcGIS 400. The one PAD-US federal historic or cultural easement established in 2022 maps over 4,051.52 m² of the base, 0.05228% of the benchmark. Its link to the reported no-disturbance reservation is unknown. Obtain the recorded instruments before relying on any use.

The report supplements the original diligence records under `data/snowrecon_us_due_diligence/sweet-grass-close.json`. For replay, run `python scripts/snowrecon_sweet_grass_close.py SCRATCH STEP` with an empty external directory, in order `acquire`, `terrain`, `publish`. Live layers can change. The builder retains the checked GLO observations and uses the mineral review pinned in the ledger. Getting-there distances are kilometres from the existing access table. Point indexes can change when other decks refresh. The lidar meter reserved 162,051,742 bytes. Scratch occupied 42 MiB and free disk stayed above 5 GiB.

### How to read the steep warning

Twelve connected layouts miss only the raw steep gate. Both the cat loop and the descent back to its start touch zero sustained steep cells. Their status is `confirmed_with_steep_review`, including Base + North + East, Base + North + West and the five-lot layout. The ledger preserves the raw evaluator result as `strict_status`. Base, Base + South, Base + East and Base + East + South clear every gate. Base + East is the smallest of these with mapped road contact. The remaining twelve include ten disconnected diagnostics and two singles with additional misses. This comparison leaves the published tiers unchanged.
