# Thai distressed run · 2026-12-17

10402 Thai land and house listings tracked.

## Sources

| Step | Status | Rows | Note |
|---|---|---|---|
| propertyhub | ✅ ok | 2195 scraped / 2164 held | by province: [('Chiang Mai', 524), ('Prachuap Khiri Khan', 494), ('Surat Thani', 279), ('Chiang Rai', 275), ('Nakhon Ratchasima', 275), ('Phuket', 119), ('Krabi', 85), ('Trang', 37), ('Phang Nga', 32), ('Chumphon', 25),  |
| fazwaz-south | ✅ ok | 748 scraped / 599 held | by province: [('Songkhla', 81), ('Nakhon Si Thammarat', 80), ('Phang Nga', 79), ('Krabi', 61), ('Koh Samui', 60), ('Phuket', 57), ('Chumphon', 44), ('Koh Phangan', 35), ('Koh Lanta', 28), ('Koh Yao', 27), ('Trang', 19),  |
| dotproperty | ✅ ok | 5323 scraped / 2652 held | merged: 2655 new DotProperty rows (1144 dropped as FazWaz dupes); total 87673 / by province: [('Phuket', 786), ('Prachuap-khiri-khan', 709), ('Surat-thani', 467), ('Phangnga', 413), ('Krabi', 213), ('Nakhon-si-thammarat' |
| bam | ⛔ incomplete · 3d FAILING | 0 scraped / 3231 held | FAILING FOR 3 CONSECUTIVE DAYS. not merged, kept the old rows: land: HTTP Error 403: Forbidden; commercial: HTTP Error 403: Forbidden; condominium: HTTP Error 403: Forbidden |
| thailand-property | ⏸ off |  | its scraper reads at most 500 listings a run, so it can't give a complete snapshot to replace the old rows (follow-up) |
| clean | ✅ ok |  | countries now: [('USA', 21170), ('Japan', 20792), ('Thailand', 15749), ('Canada', 5097), ('Cyprus', 5005), ('Costa Rica', 4287), ('Austria', 3234), ('Portugal', 2244), ('Malaysia', 2145), ('Chile', 1854), ('Poland', 1349 |
| history | ✅ ok |  | history 2026-12-18: 101592 URLs tracked, +6607 new, 39 price changes / enriched 87666 listings; distress changed on 5468 |
| companies | ✅ ok |  | th_company_lookup: nothing to look up |
| pressure | ✅ ok |  | 44 TH-J1Z2BC chiang rai $268,528: bank NPA (forced sale); 1706 days on the market; 2% of the area's price per m² / 44 TH-KCNKJP nakhon si thammarat $508,278: bank NPA (forced sale); 1706 days on the market; 5% of the are |

## Alerts: they just blinked

- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-HYSMFR) · ฿3,800,000 ($105,556) · 0.33 rai · pressure 24 · **pressure 12 -> 24** · 546 days on the market; urgent-sale wording
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-TWMWQ8) · ฿251,000 ($6,972) · 1.99 rai · pressure 46 · **pressure 0 -> 46** · bank NPA (forced sale); 1706 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SZD8P0) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · **pressure 0 -> 46** · bank NPA (forced sale); 1706 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2B0D4K) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · **pressure 0 -> 46** · bank NPA (forced sale); 1706 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-20HE6Y) · ฿251,000 ($6,972) · 1.99 rai · pressure 46 · **pressure 0 -> 46** · bank NPA (forced sale); 1706 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2KW94M) · ฿253,000 ($7,028) · 2.01 rai · pressure 46 · **pressure 0 -> 46** · bank NPA (forced sale); 1706 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-QKHHAD) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · **pressure 0 -> 46** · bank NPA (forced sale); 1706 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MRDVWE) · ฿248,000 ($6,889) · 1.96 rai · pressure 46 · **pressure 0 -> 46** · bank NPA (forced sale); 1706 days on the market; listed by 2 agencies
- [คลองหลวง, Pathum Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-A20ZAF) · ฿6,253,000 ($173,694) · 0.99 rai · pressure 46 · **pressure 0 -> 46** · bank NPA (forced sale); 1706 days on the market; listed by 2 agencies
- [หนองหาน, Udon Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2HX30A) · ฿49,000,000 ($1,361,111) · 189.34 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1093 days on the market; 34% of the area's price per m²
- [แม่จัน, Chiang Rai](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-J1Z2BC) · ฿9,667,000 ($268,528) · 232.12 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1706 days on the market; 2% of the area's price per m²
- [หัวไทร, Nakhon Si Thammarat](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-KCNKJP) · ฿18,298,000 ($508,278) · 217.83 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1706 days on the market; 5% of the area's price per m²
- [วัฒนานคร, Sa Kaeo](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-J7PNT9) · ฿11,583,000 ($321,750) · 153.2 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1706 days on the market; 12% of the area's price per m²
- [เขาย้อย, Phetchaburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-7792KY) · ฿32,078,000 ($891,056) · 152.75 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1706 days on the market; 20% of the area's price per m²
- [เมืองอุดรธานี, Udon Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-G71PJ9) · ฿14,856,000 ($412,667) · 70.74 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1634 days on the market; 28% of the area's price per m²
- [เมืองประจวบคีรีขันธ์, Prachuap Khiri Khan](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-YJ1BMD) · ฿26,600,000 ($738,889) · 92.01 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1449 days on the market; 8% of the area's price per m²
- [ด่านมะขามเตี้ย, Kanchanaburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-DXV3VG) · ฿11,904,000 ($330,667) · 94.47 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1040 days on the market; 38% of the area's price per m²
- [เมืองประจวบคีรีขันธ์, Prachuap Khiri Khan](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-AJ8CK0) · ฿32,217,000 ($894,917) · 76.89 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1025 days on the market; 12% of the area's price per m²
- [คำตากล้า, Sakon Nakhon](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-DHZW4J) · ฿6,589,000 ($183,028) · 87.15 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 799 days on the market; 18% of the area's price per m²
- [แม่จัน, Chiang Rai](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-WH7HT2) · ฿6,218,000 ($172,722) · 118.42 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1706 days on the market; 2% of the area's price per m²
- [เกาะยาว, Phang Nga](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-JYH10B) · ฿39,551,000 ($1,098,639) · 86.7 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1706 days on the market; 18% of the area's price per m²
- [ฝาง, Chiang Mai](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-67ED7S) · ฿22,225,000 ($617,361) · 70.55 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1706 days on the market; 10% of the area's price per m²
- [พนมทวน, Kanchanaburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-PQQSTT) · ฿15,252,000 ($423,667) · 71.86 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1706 days on the market; 63% of the area's price per m²
- [พังโคน, Sakon Nakhon](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-Q2X2CF) · ฿9,056,000 ($251,556) · 86.28 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1706 days on the market; 25% of the area's price per m²
- [โนนไทย, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-T626DJ) · ฿5,815,000 ($161,528) · 92.29 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1706 days on the market; 7% of the area's price per m²
- [บ่อพลอย, Kanchanaburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-Y5W718) · ฿8,061,000 ($223,917) · 76.77 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1706 days on the market; 31% of the area's price per m²
- [ทับคล้อ, Phichit](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-FVPRDP) · ฿33,010,000 ($916,944) · 78.59 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1706 days on the market; 28% of the area's price per m²
- [นาดี, Prachin Buri](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-9N1A8F) · ฿16,280,000 ($452,222) · 97.42 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1706 days on the market; 39% of the area's price per m²
- [เมืองกาญจนบุรี, Kanchanaburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-17KKG9) · ฿3,989,000 ($110,806) · 25.32 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1660 days on the market; 47% of the area's price per m²
- [บ้านแหลม, Phetchaburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-GNS9MH) · ฿13,694,000 ($380,389) · 46.58 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1396 days on the market; 28% of the area's price per m²
- [อ่าวลึก, Krabi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-4861SD) · ฿10,011,000 ($278,083) · 47.67 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1299 days on the market; 5% of the area's price per m²
- [ปลายพระยา, Krabi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-07K6BT) · ฿5,900,000 ($163,889) · 27.06 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1295 days on the market; 5% of the area's price per m²
- [พรรณานิคม, Sakon Nakhon](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-EVSY9K) · ฿2,470,000 ($68,611) · 39.2 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1208 days on the market; 15% of the area's price per m²
- [ลาดยาว, Nakhon Sawan](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-1S12MK) · ฿3,966,000 ($110,167) · 42.92 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1127 days on the market; 7% of the area's price per m²
- [บางเลน, Nakhon Pathom](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-CSEKN4) · ฿5,100,000 ($141,667) · 28.63 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1095 days on the market; 13% of the area's price per m²
- [หันคา, Chai Nat](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-03SCN3) · ฿1,286,000 ($35,722) · 25.5 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 777 days on the market; 27% of the area's price per m²
- [นาดี, Prachin Buri](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-1S68JX) · ฿12,399,000 ($344,417) · 49.2 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1706 days on the market; 59% of the area's price per m²
- [บางคล้า, Chachoengsao](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-4YN0VA) · ฿30,800,000 ($855,556) · 52.77 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1706 days on the market; 17% of the area's price per m²
- [จอมทอง, Chiang Mai](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-B1F0G6) · ฿7,959,000 ($221,083) · 47.38 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1706 days on the market; 5% of the area's price per m²
- [พัฒนานิคม, Lopburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-3JCBJF) · ฿10,000,000 ($277,778) · 59.77 rai · pressure 44 · **pressure 0 -> 44** · bank NPA (forced sale); 1706 days on the market; 57% of the area's price per m²

## New today

Nothing today.

## Candidates to check by hand

- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-TWMWQ8) · ฿251,000 ($6,972) · 1.99 rai · pressure 46 · bank NPA (forced sale); 1706 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SZD8P0) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1706 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2B0D4K) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1706 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-20HE6Y) · ฿251,000 ($6,972) · 1.99 rai · pressure 46 · bank NPA (forced sale); 1706 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2KW94M) · ฿253,000 ($7,028) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1706 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-QKHHAD) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1706 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MRDVWE) · ฿248,000 ($6,889) · 1.96 rai · pressure 46 · bank NPA (forced sale); 1706 days on the market; listed by 2 agencies
- [คลองหลวง, Pathum Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-A20ZAF) · ฿6,253,000 ($173,694) · 0.99 rai · pressure 46 · bank NPA (forced sale); 1706 days on the market; listed by 2 agencies
- [หนองหาน, Udon Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2HX30A) · ฿49,000,000 ($1,361,111) · 189.34 rai · pressure 44 · bank NPA (forced sale); 1093 days on the market; 34% of the area's price per m²
- [แม่จัน, Chiang Rai](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-J1Z2BC) · ฿9,667,000 ($268,528) · 232.12 rai · pressure 44 · bank NPA (forced sale); 1706 days on the market; 2% of the area's price per m²
- [หัวไทร, Nakhon Si Thammarat](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-KCNKJP) · ฿18,298,000 ($508,278) · 217.83 rai · pressure 44 · bank NPA (forced sale); 1706 days on the market; 5% of the area's price per m²
- [วัฒนานคร, Sa Kaeo](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-J7PNT9) · ฿11,583,000 ($321,750) · 153.2 rai · pressure 44 · bank NPA (forced sale); 1706 days on the market; 12% of the area's price per m²
- [เขาย้อย, Phetchaburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-7792KY) · ฿32,078,000 ($891,056) · 152.75 rai · pressure 44 · bank NPA (forced sale); 1706 days on the market; 20% of the area's price per m²
- [เมืองอุดรธานี, Udon Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-G71PJ9) · ฿14,856,000 ($412,667) · 70.74 rai · pressure 44 · bank NPA (forced sale); 1634 days on the market; 28% of the area's price per m²
- [เมืองประจวบคีรีขันธ์, Prachuap Khiri Khan](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-YJ1BMD) · ฿26,600,000 ($738,889) · 92.01 rai · pressure 44 · bank NPA (forced sale); 1449 days on the market; 8% of the area's price per m²
