# terrain gates met (steep review; easement-dependent) / alternative: start_below_floor by 44.985198910878125 m, 2.0390625 m under 150 m; open: easement terms, floor sensitivity, legal access, winter service, avalanche review, indirect control, title and sale

Ravalli County · Montana · Q6 · 1 January 2027

Two lots give the full 163.6060791015625 m return, but both tracks cross a conservation easement. Three lots allow a separate 147.9609375 m return outside it. Both tracks stay on Q03. The six-station route floor governs, so there is no discretion.

[Base pin](https://www.google.com/maps?q=46.05909826386282,-114.11510856518763) · [Alternative stop](https://www.google.com/maps?q=46.0415867201872,-114.13707533712152) · [Alternative start](https://www.google.com/maps?q=46.04314694568244,-114.13253551095278)

## One site, two routes

The original two lots suffice for the smaller loop. Adding lots raises modeled private capacity without changing either track. Before M38, ranks 70 and 56 returned 144.5655517578125 m. M labels follow [the #706 comparison](ravalli/alternative/variants.json) at ed9ecff1. Q labels index the [15 retained lots](ravalli/alternative/basin/retained.json) in cadastral sort order.

|Layout|Return / gap (m)|Days / supported m|Over 35° (%) / longest m|
|---|---|---|---|
|51 · two · Q06 + Q11|163.6060791015625 / 359.27110475571095|8.511692958363282 / 340.3442688625594|2.308997071858362 / 76.36753236814714|
|70 + M38 · M02 + M04 + M38|163.6060791015625 / 359.27110475571095|8.96559575423003 / 340.3442688625594|2.2208969777170293 / 76.36753236814714|
|56 + M38 · M01 + M02 + M04 + M38|163.6060791015625 / 359.27110475571095|9.836229951132214 / 340.3442688625594|4.067216113212222 / 102.0|
|51 · five · Q06 + Q10 + Q11 + Q12 + Q14|163.6060791015625 / 359.27110475571095|10.344999506435594 / 340.3442688625594|3.916657083995461 / 102.0|
|Alternative · Q03 + Q04 + Q10|147.9609375 / 961.1790221366665|Sensitivity only|9.863762592616801 / 156.0|

Each original layout has 45 stops meeting both limits. The common descent crosses 142.48215089948712 m of easement and the cat track crosses 138.76176804651283 m. The two-lot slope screen finds 14,537 m² of potential source terrain. The best avoiding stop inside the five lots gives 144.5655517578125 m, short by 5.4344482421875 m. [Original site checks and route](ravalli-163.html).

## Alternative · Q03 + Q04 + Q10

Both [tracks](ravalli/alternative/route-8.json) lie entirely on Q03. It has 27.29282768073029% below 15° for potential staging, versus 11.12% on the original lower lot. Like the [Sweet Grass trio](mt96/benchmark.json), the block combines a gentler base with high terrain. In the seven-station sensitivity only, Q10 adds the high point and 233.34778935398091 skiable acres above the floor. Q04 adds 51.746832143802024 acres. Q01 adds zero in the competing trio. The chosen trio supports more days but has more steep ground. Capacity models connected terrain for four people without refill, not six days on one line.

The [neighbour checks](ravalli/alternative/crossings.json) show Q03 shares 834.099733921243 m with Q10, which shares 1074.3331055824478 m with Q04. All are Q6. Point contacts do not connect. The [retained edges](ravalli/alternative/edges.json) use #668 width and depth per source per lot, retaining overlaps up to 5 m and trimming only larger parts. Conservation areas were overlaid separately, never clipped.

The [144 connected footprints](ravalli/alternative/choices.json) include every one-to-five-lot combination around this path in the 15-lot search. Of these, 76 clear only the lower diagnostic floor. We replayed the solo control and all such sets through three lots. Larger sets cannot improve the union ceiling on this route. Other neighbours outside that search are shown separately in the [additional pair checks](ravalli/alternative/pairs/checks.json).

The result depends on station selection. Q03 alone and Q03 + Q10 fit six stations (r² 0.5660574679814926). The start at 1563.4564208984375 m falls 44.985198910878125 m below that floor. Adding Q04 brings in station 735 (seven stations, r² 0.4529313103559222). The start clears the new floor by 38.56458348510114 m. The line itself does not improve. The governing floor is 1608.4416198093156 m. Both Q01 and Q04 change the fit without carrying either track. The lower floor of 1524.8918374133364 m is a sensitivity only, a drop of 83.54978239597926 m.

The [2019 native 1 m grid](ravalli/alternative/basin/native.json) matches #704 in both source windows. Each replay gives 147.9609375 m of 15–25° return, a mapped gap of 961.1790221366665 m and 0 m on the easement for both tracks. The [route evaluation](ravalli/alternative/evaluation.json) rules out M1 review. Supported metres and days for rows 1, 5, 6 and 8 below are seven-station sensitivities only. Road and capacity limits remain strict.

|Replay · lots|Route R0 / start margin m|Supported m / days|Over 35° % / sustained m|Result|
|---|---|---|---|---|
|[0](ravalli/alternative/stop-0.json) Q03|1608.4416198093156 / -44.985198910878125|0.0 / 0.0|0.06465043509742821 / 4.242640687119286|start_below_floor|
|[1](ravalli/alternative/stop-1.json) Q03 + Q01|1608.4416198093156 / -44.985198910878125|76.59204930541364 / 2.1878233926988973|1.9398959520612098 / 144.9411254969543|start_below_floor|
|[5](ravalli/alternative/stop-5.json) Q03 + Q01 + Q04|1608.4416198093156 / -44.985198910878125|91.88160008666364 / 4.2217707777677855|8.282899543051954 / 156.0|start_below_floor|
|[6](ravalli/alternative/stop-6.json) Q03 + Q01 + Q10|1608.4416198093156 / -44.985198910878125|215.82056493041364 / 5.3801312462073305|4.641341644163807 / 144.9411254969543|start_below_floor|
|[8](ravalli/alternative/stop-8.json) Q03 + Q04 + Q10|1608.4416198093156 / -44.985198910878125|215.82056493041364 / 6.401040338750633|9.863762592616801 / 156.0|start_below_floor|

The 422.04372260139553 m cat route peaks at 24.924320831207638°. The 427.3158005400376 m descent peaks at 24.919562556914524°. Neither has a sustained section over 35°. The block has 546.5887451171875 m of relief. D8 flow within 50 m identifies 1,354 m² of 30–50° terrain above the return, reaching 46.46807098388672° with 9.590576171875 m drop. This screen cannot establish runout or stability. Avalanche review: unresolved.

## Easement terms · terms_unknown (sources)

|Free source|Result for the original route and the alternative|
|---|---|
|[NCED and state cadastral](ravalli/alternative/plats.json)|NCED returns no feature, so purpose, access, area, year and holder are unknown there. MSDI shows 2528010.976423928 m² on the original five lots and zero on all four alternative lots checked.|
|[Montana conservation layer](ravalli/extended.json)|Nonprofit holder. Mapped conservation status alone cannot establish permission to ski, clear trees, run machinery or build a road.|
|[Montana Managed Areas](ravalli/alternative/managed.json)|Federal ranger district and national forest administrative polygons cover parts of Q04 and Q10. These are neither deed terms nor evidence of fee ownership. MTNHP index redirected.|
|[FWP Habitat Montana](https://fwp.mt.gov/conservation/landowner-programs/habitat-montana)|Program overview only. No site terms established. The nonprofit public conservation page returned 403.|
|[County planning and plats](ravalli/alternative/plats.json)|No subdivision or amended plat in the search area. Planning page 404. County easement area 2528121.222596344 m² on the original five, zero on the alternative. [County instrument](ravalli/attachment.json) previously returned 403. Neither denial was retried.|

## Control, title and access

The [four-lot screen](ravalli/alternative/control.json) found one private ranch entity across the alternatives. No direct operating, entity, mailing, IRS, subdivision, built-on or high-value flag. The same Q10 identity was compared with the [exempt Nordic parcel](ravalli/como.json). The Lake Como point is 5700.826765994695 m from the chosen trio and 5726.408948791497 m from the other trio. No operating lift or run was mapped within 25 km of the original site. USFS ski permit boundary distance in metres is unknown. No applicable geometry surfaced and the previous permit page returned 403. Trail base, indirect club control, parents, affiliates and unrecorded development links remain unresolved.

The [land screen](ravalli/alternative/primary/title.json) found historic patent signals but no mapped exchange, acquisition or right of way. Deed restrictions, reservations and legal access are unknown. [Listing snapshots](ravalli/alternative/primary/listings.json) and the [Darby index check](ravalli/alternative/sale.json) on 1 January 2027 yielded no confirming match. Sale status unknown.

|Alternative crossing|Mapped evidence|Public passage and winter service|
|---|---|---|
|Q03 · Q6|573.5757974996702 m of straight gap|no_record_found · winter unknown|
|Q10 · Q6|387.6032246367882 m of straight gap|no_record_found · winter unknown|
|Local approach|9034.027297169716 m, including 1655.0734208478098 m near private ranch roads|Continuous right unknown. County maintenance proximity covers only 833.014825456286 m. Winter unknown.|
|Highway|27.939409176273404 m|MDT published service on this segment only. No extension of rights to the private gap.|

The road margin is 38.8209778633335 m. The [county inventory](ravalli/alternative/rights.json) shows private ranch road proximity along 77.69746585264016 m. Proximity confers no right. Grade, construction and passage are unresolved. USFS and MVUM layers were unavailable. [Approach segments](ravalli/alternative/roads.json) · [Source log](ravalli/alternative/requests.json).

## Getting there · straight-line kilometres

|Layout|Airstrip / public / airline / major|Town / 50k / 100k|
|---|---|---|
|51 · two|6.3 / 20.9 / 94.7 / 324.0|6.8 / 90.4 / 297.0|
|70 + M38|6.4 / 21.0 / 94.8 / 324.0|6.8 / 90.4 / 297.1|
|56 + M38|6.1 / 21.3 / 95.1 / 323.5|6.2 / 90.8 / 296.9|
|51 · five|6.1 / 21.3 / 95.2 / 323.4|6.2 / 90.8 / 296.9|
|Alternative|4.4 / 21.9 / 95.8 / 322.1|4.5 / 91.5 / 295.9|

The [paired extensions](ravalli/alternative/pairs/checks.json) outside the original search, X17 and X20, both leave the Q03 start 44.985198910878125 m below their own floors. The [second three-lot replay](ravalli/alternative/stop-6.json) retains all seven travel fields and its own snow fit.
