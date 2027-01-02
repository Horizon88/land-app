# West Mountains · all 15 returns below 150 m

Valley County, Idaho · 1 January 2027

The longest native return drops 117.040771484375 m, short by 32.959228515625 m. It starts 132.8535741611597 m above the local floor and ends 160.34522267072253 m from a mapped route. No layout qualifies for discretion.

[Back to map viewer](../../index.html#snowrecon) · [Idaho rank 6 · Open on map](../../index.html?plot=D-us-front117-rank-6#snowrecon-dossier-us-front117) · [Idaho rank 16 · Open on map](../../index.html?plot=D-us-front117-rank-16#snowrecon-dossier-us-front117) · Grant groups have no group deck row in this inventory. · [Base 14](https://www.google.com/maps?q=44.4790775433869,-115.86600376236994) · [Return head 14](https://www.google.com/maps?q=44.47877638730276,-115.86287857984723) · [Base 16](https://www.google.com/maps?q=44.6103045975096,-115.9710928493955) · [Return head 16](https://www.google.com/maps?q=44.608050375341186,-115.96969599419677) · [MT-O19 freeze](../report-ready/mt-o19-native.html)

## Boise and West Mountains queue

|County|Reviewed|Prior corridor|Queued|Measured|
|---|---|---|---|---|
|Boise|90|0|90|0|
|Valley|715|264|436|15|
|Total|805|264|526|15|

The [805 positions](inventory.json) follow the [Front inventory](../king101/README.md) in its native priority order. We reserved all 264 alternatives on corridors 1 and 5 because those two blocks already had measurements. Those alternatives have no new measurement. The next 15 are all Valley layouts on corridors 6 and 16. Gem had no open geometry. Lemhi, Custer, Butte and Bingham were outside this queue.

The [original corridor tracks](../king101/Front/corridors.json) supply the 10 m ranking estimates. Median and 90th-percentile ratios order the screen and test potential only. No mask excluded a layout or clipped a track. Each positive-edge union has a matching recorded block in the [neighbour ledger](../king101/Front/contacts.json). Original lot boundaries retain every public overlap within 5 m on both dimensions. The largest among the twelve lots is 0.6773993696488987 m.

## Native stop search

The [first grid](6/native.json) and [second grid](16/native.json) have zero holes and zero mismatches in six contributing 1 m windows. A seventh window had no valid cells. The [first two fits](6/fits.json) use nine stations and the [next thirteen](16/fits.json) use eight. Floors apply to starts. The final column gives the deficit after checking starts and the road limit of 1000 m.

|Position · lots|10 m estimate|Native m / start margin m|Eligible m / gap m|Short m|
|---|---|---|---|---|
|[14 · V01 + V02 + V03](stop-14.json)|274.2887977236096|102.271240234375 / +13.018454656521726|102.271240234375 / 14.324297528295844|47.728759765625|
|[15 · V02 + V03](stop-15.json)|274.2887977236096|102.271240234375 / +13.018454656521726|102.271240234375 / 14.324297528295844|47.728759765625|
|[16 · V04 + V05 + V10](stop-16.json)|228.58794345622778|117.040771484375 / +132.8535741611597|117.040771484375 / 160.34522267072253|32.959228515625|
|[17 · V05 + V06 + V10](stop-17.json)|228.58794345622778|117.040771484375 / +132.8535741611597|117.040771484375 / 160.34522267072253|32.959228515625|
|[18 · V05 + V07 + V10](stop-18.json)|228.58794345622778|117.040771484375 / +132.8535741611597|117.040771484375 / 160.34522267072253|32.959228515625|
|[19 · V05 + V08 + V10](stop-19.json)|228.58794345622778|117.040771484375 / +132.8535741611597|117.040771484375 / 160.34522267072253|32.959228515625|
|[20 · V05 + V09 + V10](stop-20.json)|228.58794345622778|117.040771484375 / +132.8535741611597|117.040771484375 / 160.34522267072253|32.959228515625|
|[21 · V05 + V10 + V11](stop-21.json)|228.58794345622778|117.040771484375 / +132.8535741611597|117.040771484375 / 160.34522267072253|32.959228515625|
|[22 · V05 + V10 + V12](stop-22.json)|228.58794345622778|117.040771484375 / +132.8535741611597|117.040771484375 / 160.34522267072253|32.959228515625|
|[23 · V06 + V08 + V10](stop-23.json)|228.58794345622778|69.259033203125 / +172.3777440830347|69.259033203125 / 11.33131684806123|80.740966796875|
|[24 · V06 + V09 + V10](stop-24.json)|228.58794345622778|72.1141357421875 / -10.298159237277787|69.259033203125 / 11.33131684806123|80.740966796875|
|[25 · V06 + V10 + V11](stop-25.json)|228.58794345622778|69.259033203125 / +172.3777440830347|69.259033203125 / 11.33131684806123|80.740966796875|
|[26 · V06 + V10 + V12](stop-26.json)|228.58794345622778|69.259033203125 / +172.3777440830347|69.259033203125 / 11.33131684806123|80.740966796875|
|[27 · V07 + V08 + V10](stop-27.json)|228.58794345622778|80.345703125 / -43.15545904196529|61.2239990234375 / 407.7763879918351|88.7760009765625|
|[28 · V07 + V09 + V10](stop-28.json)|228.58794345622778|80.345703125 / -43.15545904196529|61.2239990234375 / 407.7763879918351|88.7760009765625|

Positions 24, 27 and 28 have unrestricted starts below their own floors. The [above-floor check](16/starts.json) gives 69.259033203125 m for 24 and 61.2239990234375 m for 27 and 28. Recorded route files and D8 values describe the unrestricted descent, including those three diagnostic lines. No route reached 150 m, even without a floor or road limit.

## Terrain warnings

|Position|Supported m|Above 35° %|Longest steep m|D8 m²|
|---|---|---|---|---|
|14|371.2232886408967|4.084681543033679|58.242640687119284|[2889](route-14.json)|
|15|371.2232886408967|4.3877426656220075|58.242640687119284|[2889](route-15.json)|
|16|310.1277440830347|1.7943762944561852|42.72792206135785|[29391](route-16.json)|
|17|310.1277440830347|2.420056322663157|42.72792206135785|[29391](route-17.json)|
|18|310.1277440830347|2.147909698412809|42.72792206135785|[29391](route-18.json)|
|19|310.1277440830347|2.7040862124597576|42.72792206135785|[29391](route-19.json)|
|20|310.1277440830347|2.3877598330886327|42.72792206135785|[29391](route-20.json)|
|21|325.6318944736597|2.566422337891658|42.72792206135785|[29391](route-21.json)|
|22|310.1277440830347|2.95861289139022|42.72792206135785|[29391](route-22.json)|
|23|310.1277440830347|3.148331768305896|30.0|[1251](route-23.json)|
|24|310.1277440830347|2.62006629884952|30.0|[1288](route-24.json)|
|25|325.6318944736597|2.9619029175925347|30.0|[1251](route-25.json)|
|26|310.1277440830347|3.4125084392070217|42.426406871192846|[1251](route-26.json)|
|27|310.1277440830347|2.5876114922486035|29.698484809834994|[2064](route-27.json)|
|28|310.1277440830347|2.2891162166694614|29.698484809834994|[2064](route-28.json)|

Cat and descent tracks avoid sustained slopes over 35°. The D8 screen describes terrain draining toward the descent. Avalanche stability remains unknown. The [recorded flags and operating checks](parcels.json) show no improvement, high-value or operating match on these twelve lots. Indirect resort control, subdivision, deed limits, easements, passage, winter service and sale status remain unknown. Road gaps measure distance only.

## Getting there · straight-line kilometres

|Position|Strip / public / airline / major|Town / 50k / 100k|
|---|---|---|
|14|10.6 / 10.6 / 104.8 / 104.8|13.1 / 101.4 / 101.4|
|15|11.1 / 11.1 / 104.9 / 104.9|13.6 / 101.5 / 101.5|
|16|9.6 / 13.2 / 117.8 / 117.8|12.4 / 114.2 / 114.2|
|17|10.1 / 12.4 / 117.0 / 117.0|11.6 / 113.4 / 113.4|
|18|9.6 / 12.4 / 117.0 / 117.0|11.5 / 113.4 / 113.4|
|19|10.0 / 12.3 / 116.9 / 116.9|11.5 / 113.3 / 113.3|
|20|9.9 / 12.0 / 116.6 / 116.6|11.1 / 113.0 / 113.0|
|21|10.1 / 12.3 / 116.9 / 116.9|11.6 / 113.3 / 113.3|
|22|10.1 / 12.1 / 116.7 / 116.7|11.4 / 113.1 / 113.1|
|23|10.3 / 11.9 / 116.4 / 116.4|11.1 / 112.9 / 112.9|
|24|10.1 / 11.6 / 116.1 / 116.1|10.8 / 112.6 / 112.6|
|25|10.4 / 11.9 / 116.4 / 116.4|11.2 / 112.9 / 112.9|
|26|10.4 / 11.7 / 116.2 / 116.2|11.0 / 112.7 / 112.7|
|27|9.6 / 12.0 / 116.6 / 116.6|11.1 / 113.0 / 113.0|
|28|9.6 / 11.7 / 116.3 / 116.3|10.8 / 112.7 / 112.7|

## Eastern Oregon · ownership grouping only

The [original corners](../eor100/corners.json) and [recovered windows](../king101/fill.json) give 1520 corner observations. The Grant County check found 126 observations with matching positive edges and 91 [connected groups](groups.json). A group describes ownership adjacency only. No site layout or lidar result is assigned. The Cascades were excluded.

|County|Matching edge|No verified edge|Public|Unknown|Excluded|
|---|---|---|---|---|---|
|Grant|126|151|134|25|0|
|Union|0|0|0|172|0|
|Baker|0|0|0|352|1|
|Umatilla|0|0|0|232|4|
|Wallowa|0|0|0|321|2|

Only Grant exposes a usable recorded field. Mailing similarity cannot establish common ownership in Umatilla. The [comparison ledger](east.json) retains unknown records and places seven resort or club exclusions last. No eastern Oregon lidar was requested.

[Methods](README.md) · [Results](results.json) · [Source log](../report-ready/o19/block/freeze/requests.json) · [Disk and meter](../report-ready/o19/block/freeze/disk.json)
