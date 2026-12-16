# Thai distressed run · 2026-12-15

3825 Thai land and house listings tracked.

## Sources

| Step | Status | Rows | Note |
|---|---|---|---|
| propertyhub | ⛔ incomplete · 8d FAILING | 2150 scraped / 1761 held | FAILING FOR 8 CONSECUTIVE DAYS. not merged, kept the old rows: Chiang Rai: 23 of 277 listings had no coordinates |
| fazwaz-south | ✅ ok | 748 scraped / 404 held | by province: [('Songkhla', 81), ('Nakhon Si Thammarat', 80), ('Phang Nga', 79), ('Koh Samui', 62), ('Krabi', 61), ('Phuket', 60), ('Chumphon', 43), ('Koh Phangan', 36), ('Koh Lanta', 28), ('Koh Yao', 27), ('Trang', 19),  |
| dotproperty | ⛔ incomplete | 5319 scraped / 309 held | not merged, kept the old rows: Krabi: expected 526 unique listings, found 523; Phuket: expected 1524 unique listings, found 1522; Phang-Nga: expected 605 unique listings, found 599; Prachuap-Khiri-Khan: expected 1326 uni |
| bam | ⛔ incomplete | 0 scraped / 0 held | not merged, kept the old rows: land: HTTP Error 403: Forbidden; commercial: HTTP Error 403: Forbidden; condominium: HTTP Error 403: Forbidden |
| thailand-property | ⏸ off |  | its scraper reads at most 500 listings a run, so it can't give a complete snapshot to replace the old rows (follow-up) |
| clean | ✅ ok |  | countries now: [('USA', 20935), ('Japan', 20757), ('Thailand', 8457), ('Canada', 5097), ('Costa Rica', 4281), ('Cyprus', 3948), ('Austria', 3234), ('Portugal', 2244), ('Malaysia', 2145), ('Chile', 1854), ('Poland', 1349) |
| history | ✅ ok |  | history 2026-12-16: 90309 URLs tracked, +281 new, 15 price changes / enriched 78261 listings; distress changed on 301 |
| companies | ✅ ok |  | th_company_lookup: nothing to look up |
| pressure | ✅ ok |  | 33 TH-8R0XSQ samui $303,000: 1054 days on the market; company-held (offers company ownership / share transfer) / 33 TH-KQ2SKJ surat thani $459,000: company-held (offers company ownership / share transfer); 426 days on th |

## Alerts: they just blinked

- [Koh Samui, Koh Samui](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SSKY0K) · ฿150,000,000 ($4,166,667) · 14.0 rai · pressure 0 · **price cut 31%**
- [Koh Samui, Koh Samui](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-TJGV28) · ฿4,500,000 ($125,000) · 0.65 rai · pressure 0 · **price cut 30.9%**
- [Koh Samui, Koh Samui](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2FMV29) · ฿4,900,000 ($136,111) · 0.49 rai · pressure 0 · **price cut 54%**
- [Mueang Krabi, Krabi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-DX8Y4A) · ฿690,000 ($19,167) · 2.5 rai · pressure 6 · **price cut 19.8%** · 6% of the area's price per m²
- [Mueang Krabi, Krabi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-P78SVB) · ฿4,500,000 ($125,000) · 1.0 rai · pressure 0 · **price cut 17.2%**
- [Thalang, Phuket](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MY56CP) · ฿75,000,000 ($2,083,333) · 5.0 rai · pressure 0 · **price cut 31%**
- [Mueang Nakhon Si Thammarat, Nakhon Si Thammarat](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-1PZKGG) · ฿35,000,000 ($972,222) · 4.0 rai · pressure 0 · **price cut 15.5%**
- [Tha Sala, Nakhon Si Thammarat](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-PYSZRV) · ฿8,000,000 ($222,222) · 0.4 rai · pressure 0 · **price cut 24.9%**
- [Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-5MCBG2) · ฿5,500,000 ($152,778) · 1.0 rai · pressure 14 · **pressure 0 -> 14** · listed by 2 agencies; 70% of the area's price per m²

## New today

Nothing today.

## Candidates to check by hand

- [Chumphon](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-YTETEG) · ฿91,841,000 ($2,551,139) · 56.27 rai · pressure 31 · price cut 22.7%; 66% of the area's price per m²
- [Prachuap Khiri Khan](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-BFQESW) · ฿10,609,000 ($294,694) · 40.39 rai · pressure 31 · price cut 22.7%; 7% of the area's price per m²
- [Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-52P795) · ฿11,382,000 ($316,167) · 16.74 rai · pressure 31 · price cut 22.7%; 9% of the area's price per m²
- [Krabi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-FAGK7D) · ฿9,170,000 ($254,722) · 4.19 rai · pressure 31 · price cut 40.9%; 44% of the area's price per m²
- [Krabi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-JJQMXV) · ฿5,682,000 ($157,833) · 3.62 rai · pressure 31 · price cut 31.8%; 32% of the area's price per m²
- [Chumphon](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-TJKRD2) · ฿3,409,000 ($94,694) · 8.21 rai · pressure 31 · price cut 40.9%; 17% of the area's price per m²
- [Phang Nga](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-3B7Z9V) · ฿6,478,000 ($179,944) · 10.0 rai · pressure 31 · price cut 52.3%; 15% of the area's price per m²
- [Krabi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-1JBBSC) · ฿1,687,000 ($46,861) · 1.09 rai · pressure 31 · price cut 36.3%; 31% of the area's price per m²
- [Phang Nga](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-QY83DK) · ฿3,247,000 ($90,194) · 5.41 rai · pressure 31 · price cut 38.1%; 14% of the area's price per m²
- [Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MT886X) · ฿21,275,000 ($590,972) · 12.28 rai · pressure 31 · price cut 25%; 23% of the area's price per m²
- [Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-KKCENY) · ฿1,838,000 ($51,056) · 6.14 rai · pressure 31 · price cut 31.8%; 4% of the area's price per m²
- [Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-PVBKRF) · ฿2,504,000 ($69,556) · 3.93 rai · pressure 31 · price cut 45.4%; 9% of the area's price per m²
- [Trang](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-F5FRP0) · ฿4,951,000 ($137,528) · 3.64 rai · pressure 31 · price cut 22.7%; 54% of the area's price per m²
- [Chumphon](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-288M6T) · ฿1,450,000 ($40,278) · 3.54 rai · pressure 31 · price cut 52.3%; 17% of the area's price per m²
- [Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-EA1E1B) · ฿4,970,000 ($138,056) · 2.68 rai · pressure 31 · price cut 34.9%; 25% of the area's price per m²
