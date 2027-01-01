# terrain gates met (steep review); open: easement terms, legal access, winter service, avalanche review, indirect control, title and sale

Ravalli County, Montana · 1 January 2027 · Q6 · Rank 51 plus lot 29

Two lots contain the 163.6060791015625 m return and support 8.511692958363282 modeled private days. All 45 qualifying descents cross the conservation easement. The public map does not establish permission for snowcats or clearing.

[Base pin](https://www.google.com/maps?q=46.05909826386282,-114.11510856518763) · [Two lots](ravalli/stop-100.json) · [Five lots](ravalli/stop-105.json) · [Source log](ravalli/requests.json)

## What changes with two lots · Rules 1–3 and 8

The smallest measured loop uses 13127429101010000 for the high ground and 13127432101010000 for the lower 299.44 m of descent and the entire straight connector. Both lots are in Q6. The five-lot comparison adds 13127431101010000, 13127432101020000 and 13127432101040000. The three additions increase modeled capacity without improving return or road reach.

Compared with the [Sweet Grass trio](mt96/benchmark.json), the lower parcel offers little gentle staging. Only 11.12% is below 15°. The proposed connector is a distance measurement. Its grade and construction feasibility are unknown. [Parcel slopes and route geometry](../mtqueue111/site.json).

|Measure|Two lots|Five lots|
|---|---|---|
|Return, m|163.6060791015625|163.6060791015625|
|Mapped gap, m|359.27110475571095|359.27110475571095|
|Stops clearing both limits|45 of 163,888|45 of 253,257|
|Full relief, m|487.4493408203125|617.10302734375|
|Supported vertical, m|340.3442688625594|340.3442688625594|
|Private days, four people without refill|8.511692958363282|10.344999506435594|
|Above 35°|2.308997071858362%|3.916657083995461%|
|Longest sustained steep section, m|76.36753236814714|102|

## Easement and alternatives · Rules 5 and 7

The [two-lot overlay](ravalli/pair-overlay.json) covers 63.63814306715121% of the smaller site, a majority. Dropping the other three lots does not remove the easement. The [Montana layer](ravalli/extended.json) identifies a conservation easement with a nonprofit holder. [Ravalli County](ravalli/county.json) maps 110.246172416 m² more than the state across the five lots. The earlier state measurement stays the route reference. The [county attachment](ravalli/attachment.json) returned HTTP 403 on 1 January 2027. Restrictions on clearing, machinery, road work and winter recreation are unknown.

|Five-lot overlay|Area or length|Interpretation|
|---|---|---|
|County conservation|2528121.222596344 m²|Largest layer, partial|
|Montana conservation|2528010.976423928 m²|38.932093982099744%|
|NCED and PAD-US|0 m² each|No mapped intersection|
|Published descent|142.48215089948712 m|Terms unknown|
|Cat climb|138.76176804651283 m|Terms unknown|
|Straight connector|0 m|Access unknown|

[All 45 qualifying stops](ravalli/alternatives.json) remain in the record. A separate search prohibited every downhill edge touching the state easement. No route reached 150 m. The best on the five lots returned 144.5655517578125 m with a mapped gap of 117.9667666482655 m, short by 5.4344482421875 m. The shortest intersection on the original grid paths is 142.48178168489164 m. The sub-millimetre difference from the [published line](../mtqueue111/overlay.json) reflects intersecting in projected coordinates instead of projecting the geographic intersection.

Across all adjacent Q6 land, the [upper bound](ravalli/bound.json) outside mapped easements is 147.9609375 m at 961.1790221366665 m. [Layout 103](ravalli/stop-103.json) is 2.0390625 m short and starts at 1563.4564208984375 m, below its 1608.4416198093156 m floor. The 15-parcel union bounds possible paths only. Every measured site uses five lots or fewer.

## Resort and club checks · Rule 10

|Check|Outcome|Evidence|
|---|---|---|
|Operating footprint|no_match|[OpenSkiMap](ravalli/ski.json) has one Nordic point 7319.967881854982 m away. No operating lifts or runs within 25 km. Proximity is a trigger only.|
|Lake Como point|no_match|[DNRC exempt parcel](ravalli/como.json) differs on entity and full mailing tuple. No exact club entity match.|
|Nordic trail base|unresolved|The [club map](https://www.bitterrootxcskiclub.net/wp-content/uploads/2022/12/Como-Ski-Trails.pdf) shows boat ramp parking and trails maintained with Bitterroot National Forest. The map point alone cannot identify the parking parcel. The county road search and state watercraft layer did not resolve it.|
|USFS ski permit boundary|unresolved|No applicable boundary located in ArcGIS searches. Bitterroot permit page returned 403.|
|Operating names and exempt organizations|no_match|[Five individual checks](ravalli/control.json) against 5,676 operating entries, 9,679 normalized IRS Montana entries and the three Yellowstone Club entity and mailing controls.|
|Subdivision and survey|no_match|No cadastral subdivision or [survey flag](../mtqueue111/overlay.json) on any of the five. Independent plat coverage unknown.|
|Development and construction|no_match|No assessed building or high-value flag on the five. [All Q6 flags](ravalli/flags.json).|
|Manual list|unresolved|Parent companies, development affiliates, indirect private club control and unmapped resort plats remain unknown.|

## Access and winter service · Rule 7

[County road inventory and maintenance](ravalli/rights.json) show a private ranch road near the base. Maintenance comparisons use a 12 m tolerance. Overlapping bands cannot be added. The straight gap stays on the lower parcel. No legal public passage has been demonstrated.

|Crossing or segment|Distance|Rights and winter evidence|
|---|---|---|
|13127432101010000 · Q6|359.27110475571095 m|no_record_found · Private ranch classification nearby for 40.965444419008506 m. No public maintenance match. Winter unknown.|
|Local S1400|10766.422924428316 m|no_record_found · 2078.925094637503 m near private ranch roads. Only 833.014825456286 m near county maintenance. Winter unknown.|
|Final S1200|27.939409176273404 m|Published MDT winter service over the segment. Passage through preceding segments unknown.|

[Approach geometry](../mtqueue111/roads.json) · USFS roads and MVUM seasonal services timed out on 1 January 2027 at 11:10:44 UTC. MLRS returned no right-of-way case along the approach. The [title layers](../mtqueue111/title.json) show a historical patent indicator over 5832.696218279318 m² on 31, outside the smaller pair. No exchange or acquisition polygon intersects. One recorded ranch entity across five lots. Deed limits, reservations and exchange history unknown.

## Sale evidence · Rule 7

|Public check on 1 January 2027|Result|
|---|---|
|[Four listing snapshots](../mtqueue111/listings.json)|not_found within 250 m on all four|
|[Local index and Darby page](ravalli/darby.json)|Exact parcel identifiers not_found in returned HTML. No visible price results on the Darby page.|
|[LandWatch and Land.com](ravalli/pages.json)|403 each|
|[Realtor.com](ravalli/pages.json)|429|
|[LandSearch and Land And Farm](ravalli/additional.json)|403 each|

Sale status unknown. No contact, registration or purchase.

## Native terrain and avalanche exposure · Rules 4–6

[USGS 2019 native 1 m lidar](ravalli/basin/native.json) supplies the aligned 3 m analysis grid. Adding 29 improved rank 51 from 144.5655517578125 m to 163.6060791015625 m without changing the six-station fit. Both the pair and five lots use stations 433, 662, 727, 760, 835 and 836. R² is 0.5660574679814926 and the floor is 1608.4416198093156 m. Start elevation is 1735.4293212890625 m. Capacity precedes any use restrictions. Storm interval unknown.

The [426.11 m cat climb and 441.93 m downhill return](../mtqueue111/route-105.json) avoid sustained steep cells. Their respective maximum grades are 24.996° and 24.989°. The separate five-lot summit climb is 1940.51 m. The descent begins below the summit.

The [two-lot replay](ravalli/route-100.json) reproduced both paths exactly. It counts 14,537 m² of potential source terrain inside the pair. The remaining 2,404 m² on neighbouring ground still matter.

avalanche review: unresolved. [Native D8 tracing](ravalli/avalanche.json) identifies 16,941 m² of potential source terrain above first entry into the 50 m return buffer. Slopes span 30.0003° to 49.7039° and average 32.4027°. East, southeast and south account for 7,336, 3,045 and 5,625 cells. Mean [2024 USFS canopy](ravalli/years.json) is 5.895342659819373%. This is a drainage screen. It cannot establish safe runout.

The maximum source-to-entry drop is 82.4307861328125 m along the 150–200 m segment. The previous 74.0811767578125 m figure describes the highest source cell, which drains to a different point.

## Getting there · Rule 9

|Straight-line km|Two lots|Five lots|
|---|---|---|
|Airstrip|6.3|6.1|
|Public airport|20.9|21.3|
|Airline airport|94.7|95.2|
|Major airport|324.0|323.4|
|Town|6.8|6.2|
|City of 50,000 or more|90.4|90.8|
|City of 100,000 or more|297.0|296.9|

The inactive #411 comparison would read reportable_with_stated_unknowns. The flag stays off.

## Neighbour ledger

The [35 directed checks](ravalli/edges.json) include 27 positive edges. Eight contacts without a shared edge cannot connect. Internal edges appear in both directions. Two external neighbours differ on the full record. All other positive edges match Q6. The [original boundary](../mtqueue111/original.json) also shows contacts removed by trimming.

|Subject|Neighbour|Shared m · block|
|---|---|---|
|13127429101010000|13127432101010000|400.78511842094355 · Q6|
|13127429101010000|13127432101020000|400.78361860038893 · Q6|
|13127429101010000|13127430101030000|399.19336599539633 · Q6|
|13127429101010000|13127430101020000|797.9765719480117 · Q6|
|13127429101010000|13127430101010000|398.9741725124351 · Q6|
|13127429101010000|13127420101020000|1191.9339812560916 · Q6|
|13127429101010000|13127420101010000|91.57843735110616 · other_owner|
|13127431101010000|13117601101020000|529.3801535874927 · Q6|
|13127431101010000|13117706101010000|423.2168922898801 · Q6|
|13127431101010000|13117706101020000|834.099733921243 · Q6|
|13127431101010000|13127432101030000|399.79434539653465 · Q6|
|13127431101010000|13127432101010000|399.69131598035403 · Q6|
|13127431101010000|13127432101020000|799.4670990221417 · Q6|
|13127431101010000|13127336101010000|1074.3331055824478 · Q6|
|13127431101010000|13127430101030000|1281.1672217966081 · Q6|
|13127432101010000|13127432101030000|1205.7894851465626 · Q6|
|13127432101010000|13127432101040000|801.8843686544138 · Q6|
|13127432101010000|13127432101020000|1200.9923228810235 · Q6|
|13127432101010000|13127433101010000|799.7662570791416 · Q6|
|13127432101010000|13127431101010000|399.69131598035403 · Q6|
|13127432101010000|13127429101010000|1202.3533625216542 · Q6|
|13127432101020000|13127432101010000|1200.9923228810235 · Q6|
|13127432101020000|13127431101010000|799.4670990221417 · Q6|
|13127432101020000|13127429101010000|400.78361860038893 · Q6|
|13127432101040000|13127433101020000|400.4995691646126 · other_owner|
|13127432101040000|13127432101030000|401.93564046784604 · Q6|
|13127432101040000|13127432101010000|801.8843686544138 · Q6|

The [per-source audit](ravalli/basin/upper-boundary.json) keeps overlaps within 5 m on both dimensions and trims larger portions only. On 29 the PAD-US width is 10.7351879589427 m and depth is 10.718752540052323 m. The SMA and state slivers meet both limits. Easements remain in each footprint.

## Return and capacity ledger

51 is the four-lot reference. Rows 101–108 add one adjoining lot each. Row 100 is the smaller loop. Rows 201–213 add each remaining Q6 lot to that loop, using 31 as a bridge where needed. Every path reaching 150 m still intersects the easement. No eligible endpoint improves on 359.27110475571095 m of mapped gap.

Every row links to its own [footprint fit](ravalli/basin/fits.json), travel, steep share and exact stops on the [verified grid](ravalli/basin/native.json). Rows 104, 201 and 204–208 include station 735, lowering the floor to 1524.8918374133364 m without improving the return. The six-station result stands independently.

|Layout and lots|Return / gap (m)|Vertical (m) / days|
|---|---|---|
|[51](ravalli/stop-51.json) · 13127431101010000 + 13127432101010000 + 13127432101020000 + 13127432101040000|144.5655517578125 / 117.9667666482655|222.49221808130937 / 5.797071168705561|
|[101](ravalli/stop-101.json) · 13117601101020000 + 13127431101010000 + 13127432101010000 + 13127432101020000 + 13127432101040000|144.5655517578125 / 117.9667666482655|222.49221808130937 / 5.797071168705561|
|[102](ravalli/stop-102.json) · 13117706101010000 + 13127431101010000 + 13127432101010000 + 13127432101020000 + 13127432101040000|144.5655517578125 / 117.9667666482655|222.49221808130937 / 5.892449094297811|
|[103](ravalli/stop-103.json) · 13117706101020000 + 13127431101010000 + 13127432101010000 + 13127432101020000 + 13127432101040000|147.9609375 / 961.1790221366665|222.49221808130937 / 5.797071168705561|
|[104](ravalli/stop-104.json) · 13127336101010000 + 13127431101010000 + 13127432101010000 + 13127432101020000 + 13127432101040000|144.5655517578125 / 117.9667666482655|306.04200047728864 / 9.359120483294596|
|[105](ravalli/stop-105.json) · 13127429101010000 + 13127431101010000 + 13127432101010000 + 13127432101020000 + 13127432101040000|163.6060791015625 / 359.27110475571095|340.3442688625594 / 10.344999506435594|
|[106](ravalli/stop-106.json) · 13127430101030000 + 13127431101010000 + 13127432101010000 + 13127432101020000 + 13127432101040000|144.5655517578125 / 117.9667666482655|222.49221808130937 / 6.878276354669645|
|[107](ravalli/stop-107.json) · 13127431101010000 + 13127432101010000 + 13127432101020000 + 13127432101030000 + 13127432101040000|144.5655517578125 / 117.9667666482655|222.49221808130937 / 7.512852379025043|
|[108](ravalli/stop-108.json) · 13127431101010000 + 13127432101010000 + 13127432101020000 + 13127432101040000 + 13127433101010000|144.5655517578125 / 117.9667666482655|337.1070862453719 / 7.002603872097218|
|[100](ravalli/stop-100.json) · 13127429101010000 + 13127432101010000|163.6060791015625 / 359.27110475571095|340.3442688625594 / 8.511692958363282|
|[201](ravalli/stop-201.json) · 13117601101020000 + 13127429101010000 + 13127431101010000 + 13127432101010000|163.6060791015625 / 359.27110475571095|423.89405125853864 / 10.5511290789562|
|[202](ravalli/stop-202.json) · 13117706101010000 + 13127429101010000 + 13127431101010000 + 13127432101010000|163.6060791015625 / 359.27110475571095|340.3442688625594 / 9.444678274888943|
|[203](ravalli/stop-203.json) · 13117706101020000 + 13127429101010000 + 13127431101010000 + 13127432101010000|163.6060791015625 / 359.27110475571095|340.3442688625594 / 9.382327155265468|
|[204](ravalli/stop-204.json) · 13127336101010000 + 13127429101010000 + 13127431101010000 + 13127432101010000|163.6060791015625 / 359.27110475571095|423.89405125853864 / 11.070912681583138|
|[205](ravalli/stop-205.json) · 13127420101020000 + 13127429101010000 + 13127432101010000|163.6060791015625 / 359.27110475571095|423.89405125853864 / 9.111626948576397|
|[206](ravalli/stop-206.json) · 13127429101010000 + 13127430101010000 + 13127432101010000|163.6060791015625 / 359.27110475571095|423.89405125853864 / 9.134792480462426|
|[207](ravalli/stop-207.json) · 13127429101010000 + 13127430101020000 + 13127432101010000|163.6060791015625 / 359.27110475571095|423.89405125853864 / 10.360510483407994|
|[208](ravalli/stop-208.json) · 13127429101010000 + 13127430101030000 + 13127432101010000|163.6060791015625 / 359.27110475571095|423.89405125853864 / 9.318731718215144|
|[209](ravalli/stop-209.json) · 13127429101010000 + 13127431101010000 + 13127432101010000|163.6060791015625 / 359.27110475571095|340.3442688625594 / 9.382327155265468|
|[210](ravalli/stop-210.json) · 13127429101010000 + 13127432101010000 + 13127432101020000|163.6060791015625 / 359.27110475571095|340.3442688625594 / 9.020462513666661|
|[211](ravalli/stop-211.json) · 13127429101010000 + 13127432101010000 + 13127432101030000|163.6060791015625 / 359.27110475571095|340.3442688625594 / 9.633345361978094|
|[212](ravalli/stop-212.json) · 13127429101010000 + 13127432101010000 + 13127432101040000|163.6060791015625 / 359.27110475571095|340.3442688625594 / 8.96559575423003|
|[213](ravalli/stop-213.json) · 13127429101010000 + 13127432101010000 + 13127433101010000|163.6060791015625 / 359.27110475571095|340.3442688625594 / 11.657989995570547|

## Seven deferred chain layouts

The [1 m grid](ravalli/chain/native.json) reproduced the exact centre-sampled hash from #701. The historical composite hash remains unresolved. Each return falls 4.7432861328125 m short. Each start at 1864.1573486328125 m is below its 1907.3879356581638 m floor. All except 85 also lack supported vertical. No discretion applied.

|Layout and lots|Return / gap (m)|Vertical (m) / days|
|---|---|---|
|[83](ravalli/stop-83.json) · 13187103101010000 + 13187103101020000 + 13187109101020000 + 13187110101010000|145.2567138671875 / 323.2970335926984|83.15930555277373 / 3.1025067853760526|
|[84](ravalli/stop-84.json) · 13187103101010000 + 13187103101020000 + 13187110101010000|145.2567138671875 / 323.2970335926984|83.15930555277373 / 3.1025067853760526|
|[85](ravalli/stop-85.json) · 13187103101010000 + 13187103101020000 + 13187110101010000 + 13187111101020000|145.2567138671875 / 323.2970335926984|214.22558973246123 / 4.686554583955563|
|[87](ravalli/stop-87.json) · 13187103101020000 + 13187104101010000 + 13187105101010000 + 13187108101020000 + 13187110101010000|145.2567138671875 / 323.2970335926984|83.15930555277373 / 3.1025067853760526|
|[88](ravalli/stop-88.json) · 13187103101020000 + 13187104101010000 + 13187105101010000 + 13187109101010000 + 13187110101010000|145.2567138671875 / 323.2970335926984|83.15930555277373 / 3.1025067853760526|
|[89](ravalli/stop-89.json) · 13187103101020000 + 13187104101010000 + 13187105101010000 + 13187109101020000 + 13187110101010000|145.2567138671875 / 323.2970335926984|83.15930555277373 / 3.1025067853760526|
|[90](ravalli/stop-90.json) · 13187103101020000 + 13187104101010000 + 13187105101010000 + 13187110101010000|145.2567138671875 / 323.2970335926984|83.15930555277373 / 3.1025067853760526|
