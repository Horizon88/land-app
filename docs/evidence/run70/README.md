# Run 70 · LiDAR gap audit

[Gap explorer and GSI aerials](index.html) · [Tile responses](tiles.csv) · [Method and policy](../../AI_HANDOFF.md) · [Machine-readable gate values](../../../data/snowrecon_batch.json)

Zero additional plots or parcels with the switch off or on. Six assemblies qualify for testing after exclusions. Each fails both scenarios. The 16 base-band exclusions below also have diagnostic runs. Four more fall below 99%, and 共和町 7 has full coverage but no usable diagnosis.

The first column uses Run 68 municipal scan ordinals. E/I counts edge and interior patches. Δ gives the minimum to maximum per-patch half-width in metres. Each scenario shows relief, return median, return p25, median steep run (all metres) and feasible cat route length (km). The failed gates are the same on both sides. “Base” means a protected base-band contact, “full” means no gap and “miss” means near-miss. All remain outside the verified view.

|Town/base|Base/ski ha|1A %|E/I · largest m²|±Δ m|Eligible|Low|High|Failed gates|Off / on|
|---|---|---:|---|---|---|---|---|---|---|
|蘭越町/72|4.5055/2.9905|96.4529|3/0 · 2603.24|—|<99%|—|—|—|pending / <99%|
|留寿都村/7|10.3792/12.3457|99.6355|5/0 · 289.12|5–14.55|base|264.88/54.25/53.46/45.00/1.92|258.28/54.25/53.46/40.00/2.314|return,tbar|pending / base|
|留寿都村/39|4.6712/3.7463|99.9671|3/1 · 13.86|5|base|96.30/29.45/28.66/13.00/2.271|91.22/29.45/28.66/13.00/2.271|relief,return,road,tbar|pending / base|
|洞爺湖町/4|3.8833/10.4994|99.9775|1/0 · 32.35|10.41|yes|84.94/50.00/48.16/20.00/1.757|84.94/50.00/48.16/20.00/1.757|relief,return,road,tbar|pending / miss|
|壮瞥町/64|9.1304/16.9951|99.8873|4/0 · 162.22|5–5.89|yes|129.28/41.61/31.36/44.00/1.063|129.28/41.61/31.36/44.00/1.063|relief,return,tbar|pending / miss|
|伊達市/29|4.7252/2.4884|99.9386|1/0 · 44.27|7.66|base|106.93/42.56/35.23/11.00/0.526|99.49/42.56/35.23/11.00/0.537|relief,return,tbar|pending / base|
|伊達市/83|4.2438/6.7986|99.5626|1/0 · 482.99|8.17|yes|132.44/86.13/85.39/16.00/0.716|132.44/86.13/85.39/16.00/0.709|relief,return,tbar|pending / miss|
|伊達市/140|27.1911/31.1412|99.9733|2/0 · 90.67|5|base|167.79/69.85/69.28/139.50/2.325|167.79/69.85/69.28/139.50/2.325|return,steep,floor,tbar|pending / base|
|赤井川村/6|17.5779/47.5348|99.9981|1/0 · 12.16|5|base|289.46/104.63/82.33/45.00/2.197|289.46/104.63/82.33/45.00/2.197|return,tbar|pending / base|
|赤井川村/10|7.6247/6.6549|99.9649|1/0 · 50.17|15.66|base|207.95/47.67/47.36/17.50/1.261|192.30/47.67/47.36/16.00/1.241|return,tbar|pending / base|
|赤井川村/30|27.6327/0.2374|99.9326|5/0 · 116.35|5|base|237.51/50.59/45.98/24.00/1.865|237.51/50.59/45.98/24.00/1.865|return,tbar|pending / base|
|ニセコ町/12|12.5604/0.7256|99.1917|1/0 · 1074.21|6.43|base|173.75/49.17/48.59/30.50/1.032|167.22/49.17/48.59/30.50/1.04|return,tbar|pending / base|
|倶知安町/2|12.7673/0.1076|99.9697|1/0 · 39.04|5|yes|108.07/11.07/9.56/36.00/1.041|108.07/11.07/9.56/36.00/1.041|relief,return,tbar|pending / miss|
|倶知安町/33|15.3799/7.9568|99.7897|3/0 · 385.37|5–6.75|base|193.24/101.13/93.58/5.50/1.797|193.24/101.13/93.58/7.50/1.797|return,tbar|pending / base|
|倶知安町/35|6.071/18.1034|99.9962|1/0 · 9.18|6.6|base|225.17/24.35/23.62/10.00/1.675|223.53/24.35/23.62/10.00/1.675|return,tbar|pending / base|
|倶知安町/39|15.3288/12.2428|98.0600|0/5 · 3320.17|—|<99%|—|—|—|pending / <99%|
|京極町/1|16.9696/23.9273|99.9534|2/1 · 102.53|5–5.46|yes|334.64/75.09/72.33/25.50/3.477|334.64/75.09/72.33/25.50/3.477|return,road,tbar|pending / miss|
|京極町/3|10.6804/10.4145|99.9047|2/0 · 143.03|5–5.31|base|259.77/54.63/54.14/27.00/1.665|259.77/54.63/54.14/27.00/1.665|return,tbar|pending / base|
|共和町/7|7.6736/12.7188|100.0000|0/0 · 0|—|full|—|—|—|pending / full|
|共和町/27|17.7437/26.7114|97.5845|6/0 · 9125.05|—|<99%|—|—|—|pending / <99%|
|共和町/61|7.1286/5.1328|99.9758|1/0 · 29.74|5|base|126.51/42.13/41.46/57.00/2.107|125.37/42.13/41.46/57.00/2.107|relief,return,road,tbar|pending / base|
|共和町/94|3.3145/1.3712|99.7434|0/1 · 120.22|23.46|base|64.79/16.43/15.67/12.00/0.624|62.90/16.43/15.67/13.00/0.624|relief,return,tbar|pending / base|
|共和町/95|3.6193/1.6456|99.9220|1/0 · 41.09|5|base|59.52/6.54/6.30/23.00/0.961|57.08/6.54/6.30/23.00/0.961|relief,return,tbar|pending / base|
|小樽市/1|45.533/26.5062|99.8859|1/0 · 822.11|5.25|yes|539.95/109.23/108.67/100.00/2.795|539.95/109.23/108.67/100.00/2.795|return,steep|pending / miss|
|幌加内町/25|3.0142/0.9057|0.0000|5/0 · 25441.5|—|<99%|—|—|—|pending / <99%|
|枝幸町/24|86.1183/27.3886|99.8429|2/3 · 1304.41|5–9.58|base|119.79/101.54/97.29/57.50/2.773|119.79/101.54/97.29/56.00/2.773|relief,return,road,tbar|pending / base|
|枝幸町/57|3.427/4.0456|99.8730|1/0 · 95.01|5|base|51.68/38.87/38.30/16.50/1.212|48.67/38.87/38.30/16.50/1.212|relief,return,road,tbar|pending / base|

The native retry found 68 HTTP 200 responses with masked cells and six 404s. The replay reproduced every Run 68 DEM1A digest. At z16, 48 responses were 200 and four were 404. Only 6,869 of the 87,053 missing native cell centres landed on a finite parent pixel. These coarser samples do not establish native coverage. The tile log lists the retry and parent/reference requests for the in-lot gaps. No transport failures occurred.
