# Thai distressed run · 2026-12-27

11699 Thai land and house listings tracked.

## Sources

| Step | Status | Rows | Note |
|---|---|---|---|
| propertyhub | ✅ ok | 2199 scraped / 2178 held | by province: [('Chiang Mai', 525), ('Prachuap Khiri Khan', 499), ('Surat Thani', 283), ('Nakhon Ratchasima', 275), ('Chiang Rai', 273), ('Phuket', 120), ('Krabi', 86), ('Trang', 37), ('Phang Nga', 32), ('Chumphon', 21),  |
| fazwaz-south | ✅ ok | 746 scraped / 615 held | by province: [('Phang Nga', 82), ('Songkhla', 80), ('Nakhon Si Thammarat', 80), ('Koh Samui', 64), ('Phuket', 58), ('Krabi', 58), ('Chumphon', 44), ('Koh Phangan', 36), ('Koh Lanta', 34), ('Koh Yao', 29), ('Trang', 20),  |
| dotproperty | ✅ ok | 5351 scraped / 2729 held | merged: 2731 new DotProperty rows (1084 dropped as FazWaz dupes); total 200299 / by province: [('Phuket', 854), ('Prachuap-khiri-khan', 712), ('Surat-thani', 466), ('Phangnga', 410), ('Krabi', 222), ('Nakhon-si-thammarat |
| bam | ⛔ incomplete · 13d FAILING | 206 scraped / 3241 held | FAILING FOR 13 CONSECUTIVE DAYS. not merged, kept the old rows: land: HTTP Error 403: Forbidden; commercial: HTTP Error 403: Forbidden |
| thailand-property | ⏸ off |  | its scraper reads at most 500 listings a run, so it can't give a complete snapshot to replace the old rows (follow-up) |
| clean | ✅ ok |  | countries now: [('Croatia', 28126), ('UAE', 22305), ('USA', 21267), ('Japan', 21223), ('Philippines', 17927), ('Thailand', 17622), ('Paraguay', 12884), ('Uruguay', 6379), ('Italy', 6265), ('Canada', 5093), ('Cyprus', 496 |
| history | ✅ ok |  | history 2026-12-28: 217123 URLs tracked, +3580 new, 22 price changes / enriched 200293 listings; distress changed on 2258 |
| companies | ✅ ok |  | th_company_lookup: nothing to look up |
| pressure | ✅ ok |  | 46 TH-DRRDS3 kanchanaburi $28,167: bank NPA (forced sale); 1716 days on the market; listed by 2 agencies / 46 TH-H2VG2C nakhon nayok $23,333: bank NPA (forced sale); 1279 days on the market; listed by 2 agencies |

## Alerts: they just blinked

- [เชียงแสน, Chiang Rai](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-8CG96Y) · ฿77,274,000 ($2,146,500) · 71.09 rai · pressure 34 · **pressure 0 -> 34** · bank NPA (forced sale); listed by 2 agencies; 45% of the area's price per m²
- [เมืองตรัง, Trang](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-XJB75G) · ฿73,491,000 ($2,041,417) · 64.24 rai · pressure 34 · **pressure 0 -> 34** · bank NPA (forced sale); listed by 2 agencies; 52% of the area's price per m²
- [เมืองกระบี่, Krabi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-509258) · ฿53,672,000 ($1,490,889) · 14.88 rai · pressure 28 · **pressure 0 -> 28** · bank NPA (forced sale); listed by 2 agencies
- [แม่จัน, Chiang Rai](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-7JT3SQ) · ฿49,434,000 ($1,373,167) · 16.99 rai · pressure 28 · **pressure 0 -> 28** · bank NPA (forced sale); listed by 2 agencies
- [สูงเนิน, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-VH6H83) · ฿16,160,000 ($448,889) · 9.0 rai · pressure 28 · **pressure 0 -> 28** · bank NPA (forced sale); listed by 2 agencies
- [เมืองเชียงราย, Chiang Rai](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-TVT5EJ) · ฿35,991,000 ($999,750) · 7.11 rai · pressure 28 · **pressure 0 -> 28** · bank NPA (forced sale); listed by 2 agencies
- [แม่สาย, Chiang Rai](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SR4PSB) · ฿42,085,000 ($1,169,028) · 7.67 rai · pressure 28 · **pressure 0 -> 28** · bank NPA (forced sale); listed by 2 agencies
- [เมืองนครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-BGKP47) · ฿14,504,000 ($402,889) · 2.95 rai · pressure 28 · **pressure 0 -> 28** · bank NPA (forced sale); listed by 2 agencies
- [สารภี, Chiang Mai](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-QGM7JW) · ฿46,558,000 ($1,293,278) · 4.0 rai · pressure 28 · **pressure 0 -> 28** · bank NPA (forced sale); listed by 2 agencies
- [เมืองสตูล, Satun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-TW0DV7) · ฿33,204,000 ($922,333) · 6.04 rai · pressure 28 · **pressure 0 -> 28** · bank NPA (forced sale); listed by 2 agencies
- [เกาะสมุย, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-3H78HN) · ฿23,597,000 ($655,472) · 1.3 rai · pressure 28 · **pressure 0 -> 28** · bank NPA (forced sale); listed by 2 agencies
- [ลำทับ, Krabi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-QS0N8K) · ฿6,147,000 ($170,750) · 1.86 rai · pressure 28 · **pressure 0 -> 28** · bank NPA (forced sale); listed by 2 agencies
- [สูงเนิน, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-A496K8) · ฿11,086,000 ($307,944) · 2.45 rai · pressure 28 · **pressure 0 -> 28** · bank NPA (forced sale); listed by 2 agencies
- [สันกำแพง, Chiang Mai](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-K2CTNH) · ฿3,101,000 ($86,139) · 0.36 rai · pressure 28 · **pressure 0 -> 28** · bank NPA (forced sale); listed by 2 agencies
- [เมืองนครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-ZHXRXH) · ฿3,915,000 ($108,750) · 0.24 rai · pressure 28 · **pressure 0 -> 28** · bank NPA (forced sale); listed by 2 agencies
- [เวียงหนองล่อง, Lamphun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-Z28KH1) · ฿113,932,000 ($3,164,778) · 913.85 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 50% of the area's price per m²
- [เวียงหนองล่อง, Lamphun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-HTNB5E) · ฿23,184,000 ($644,000) · 196.92 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 47% of the area's price per m²
- [คลองขลุง, Kamphaeng Phet](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-JDC8T2) · ฿116,647,000 ($3,240,194) · 178.47 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 64% of the area's price per m²
- [ทุ่งเสลี่ยม, Sukhothai](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-R4GY0Y) · ฿22,042,000 ($612,278) · 164.37 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 12% of the area's price per m²
- [อินทร์บุรี, Sing Buri](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-KGEHXP) · ฿30,659,000 ($851,639) · 96.13 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 24% of the area's price per m²
- [ลำปลายมาศ, Buri Ram](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-RD5KG6) · ฿34,668,000 ($963,000) · 89.92 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 35% of the area's price per m²
- [คำตากล้า, Sakon Nakhon](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-RFF019) · ฿5,906,000 ($164,056) · 95.23 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 15% of the area's price per m²
- [บางเลน, Nakhon Pathom](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MD2PB4) · ฿56,141,000 ($1,559,472) · 71.38 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 43% of the area's price per m²
- [ทับสะแก, Prachuap Khiri Khan](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-DCE8ZS) · ฿13,729,000 ($381,361) · 40.39 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 10% of the area's price per m²
- [ลำลูกกา, Pathum Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-ASFCC2) · ฿47,764,000 ($1,326,778) · 60.31 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 33% of the area's price per m²
- [สตึก, Buri Ram](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-18402M) · ฿13,126,000 ($364,611) · 59.66 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 20% of the area's price per m²
- [บางเลน, Nakhon Pathom](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-EY1FP3) · ฿16,031,000 ($445,306) · 33.31 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 26% of the area's price per m²
- [สิชล, Nakhon Si Thammarat](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-HRCNC6) · ฿33,697,000 ($936,028) · 44.42 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 39% of the area's price per m²
- [หาดใหญ่, Songkhla](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-KC69EM) · ฿35,978,000 ($999,389) · 25.55 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 45% of the area's price per m²
- [กาญจนดิษฐ์, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-80QJFX) · ฿14,729,000 ($409,139) · 16.74 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 13% of the area's price per m²
- [บางไทร, Ayutthaya](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-D60BS9) · ฿10,457,000 ($290,472) · 18.28 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 20% of the area's price per m²
- [เขื่องใน, Ubon Ratchathani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-YVBMP8) · ฿7,994,000 ($222,056) · 15.3 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 50% of the area's price per m²
- [เมืองหนองบัวลำภู, Nong Bua Lamphu](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2G8CMB) · ฿10,725,000 ($297,917) · 20.31 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 61% of the area's price per m²
- [เมืองขอนแก่น, Khon Kaen](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-WJR195) · ฿4,600,000 ($127,778) · 19.01 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 24% of the area's price per m²
- [เมืองขอนแก่น, Khon Kaen](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-BFRKKM) · ฿3,933,000 ($109,250) · 16.25 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 24% of the area's price per m²
- [นาด้วง, Loei](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-ACS6A8) · ฿4,713,000 ($130,917) · 13.31 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 38% of the area's price per m²
- [จตุรพักตรพิมาน, Roi Et](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-J6YSNT) · ฿7,230,000 ($200,833) · 16.77 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 49% of the area's price per m²
- [ปทุมรัตต์, Roi Et](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-BCNKXM) · ฿4,019,000 ($111,639) · 21.52 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 21% of the area's price per m²
- [เมืองสกลนคร, Sakon Nakhon](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-EQGWT1) · ฿3,570,000 ($99,167) · 20.28 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 41% of the area's price per m²
- [นาแก, Nakhon Phanom](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-R7KFMW) · ฿5,082,000 ($141,167) · 13.94 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 22% of the area's price per m²

## New today

Nothing today.

## Candidates to check by hand

- [ท่าวุ้ง, Lopburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SQC01T) · ฿1,332,000 ($37,000) · 2.67 rai · pressure 63 · price cut 20%; bank NPA (forced sale); 1716 days on the market
- [ชัยบาดาล, Lopburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-98VAHK) · ฿504,000 ($14,000) · 2.0 rai · pressure 63 · price cut 21.3%; bank NPA (forced sale); 1716 days on the market
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-TWMWQ8) · ฿251,000 ($6,972) · 1.99 rai · pressure 46 · bank NPA (forced sale); 1716 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SZD8P0) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1716 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2B0D4K) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1716 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-20HE6Y) · ฿251,000 ($6,972) · 1.99 rai · pressure 46 · bank NPA (forced sale); 1716 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2KW94M) · ฿253,000 ($7,028) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1716 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-QKHHAD) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1716 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MRDVWE) · ฿248,000 ($6,889) · 1.96 rai · pressure 46 · bank NPA (forced sale); 1716 days on the market; listed by 2 agencies
- [ห้วยกระเจา, Kanchanaburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-DRRDS3) · ฿1,014,000 ($28,167) · 2.41 rai · pressure 46 · bank NPA (forced sale); 1716 days on the market; listed by 2 agencies
- [องครักษ์, Nakhon Nayok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-H2VG2C) · ฿840,000 ($23,333) · 1.0 rai · pressure 46 · bank NPA (forced sale); 1279 days on the market; listed by 2 agencies
- [คลองหลวง, Pathum Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-A20ZAF) · ฿6,253,000 ($173,694) · 0.99 rai · pressure 46 · bank NPA (forced sale); 1716 days on the market; listed by 2 agencies
- [โชคชัย, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MA7JRP) · ฿183,000 ($5,083) · 0.26 rai · pressure 46 · bank NPA (forced sale); 1716 days on the market; listed by 2 agencies
- [องครักษ์, Nakhon Nayok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SFF03P) · ฿158,000 ($4,389) · 0.25 rai · pressure 46 · bank NPA (forced sale); 1322 days on the market; listed by 2 agencies
- [โชคชัย, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-AXVM4X) · ฿208,000 ($5,778) · 0.25 rai · pressure 46 · bank NPA (forced sale); 1716 days on the market; listed by 2 agencies
