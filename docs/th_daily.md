# Thai distressed run · 2026-12-21

10714 Thai land and house listings tracked.

## Sources

| Step | Status | Rows | Note |
|---|---|---|---|
| propertyhub | ✅ ok | 2188 scraped / 2163 held | by province: [('Chiang Mai', 521), ('Prachuap Khiri Khan', 501), ('Surat Thani', 282), ('Nakhon Ratchasima', 275), ('Chiang Rai', 260), ('Phuket', 123), ('Krabi', 86), ('Trang', 37), ('Phang Nga', 32), ('Chumphon', 22),  |
| fazwaz-south | ✅ ok | 743 scraped / 597 held | by province: [('Phang Nga', 82), ('Songkhla', 81), ('Nakhon Si Thammarat', 80), ('Phuket', 61), ('Koh Samui', 61), ('Krabi', 56), ('Chumphon', 44), ('Koh Phangan', 35), ('Koh Lanta', 34), ('Koh Yao', 29), ('Trang', 20),  |
| dotproperty | ✅ ok | 5332 scraped / 2652 held | merged: 2727 new DotProperty rows (1079 dropped as FazWaz dupes); total 137194 / by province: [('Phuket', 844), ('Prachuap-khiri-khan', 712), ('Surat-thani', 471), ('Phangnga', 408), ('Krabi', 225), ('Nakhon-si-thammarat |
| bam | ⛔ incomplete · 7d FAILING | 206 scraped / 3231 held | FAILING FOR 7 CONSECUTIVE DAYS. not merged, kept the old rows: land: HTTP Error 403: Forbidden; commercial: HTTP Error 403: Forbidden |
| thailand-property | ⏸ off |  | its scraper reads at most 500 listings a run, so it can't give a complete snapshot to replace the old rows (follow-up) |
| clean | ✅ ok |  | countries now: [('USA', 21245), ('Japan', 21132), ('Thailand', 16352), ('Croatia', 8743), ('Philippines', 8636), ('UAE', 7186), ('Paraguay', 5497), ('Canada', 5086), ('Cyprus', 4992), ('Uruguay', 4547), ('Costa Rica', 44 |
| history | ✅ ok |  | history 2026-12-22: 153265 URLs tracked, +8115 new, 64 price changes / enriched 137187 listings; distress changed on 2148 |
| companies | ✅ ok |  | th_company_lookup: nothing to look up |
| pressure | ✅ ok |  | 46 TH-H2VG2C nakhon nayok $23,333: bank NPA (forced sale); 1273 days on the market; listed by 2 agencies / 46 TH-A20ZAF pathum thani $173,694: bank NPA (forced sale); 1710 days on the market; listed by 2 agencies |

## Alerts: they just blinked

- [ท่าวุ้ง, Lopburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SQC01T) · ฿1,332,000 ($37,000) · 2.67 rai · pressure 63 · **pressure 38 -> 63** · price cut 20%; bank NPA (forced sale); 1710 days on the market
- [ห้วยกระเจา, Kanchanaburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-FW8755) · ฿1,005,000 ($27,917) · 2.42 rai · pressure 28 · **pressure 0 -> 28** · bank NPA (forced sale); listed by 2 agencies
- [องครักษ์, Nakhon Nayok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-44TKGA) · ฿800,000 ($22,222) · 1.0 rai · pressure 28 · **pressure 0 -> 28** · bank NPA (forced sale); listed by 2 agencies
- [โชคชัย, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-DP0J9X) · ฿200,000 ($5,556) · 0.25 rai · pressure 28 · **pressure 0 -> 28** · bank NPA (forced sale); listed by 2 agencies
- [โชคชัย, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-9HK9KM) · ฿200,000 ($5,556) · 0.25 rai · pressure 28 · **pressure 0 -> 28** · bank NPA (forced sale); listed by 2 agencies
- [หนองจอก, Bangkok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-Q9EYQV) · ฿7,380,000 ($205,000) · 9.64 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 13% of the area's price per m²
- [บางคล้า, Chachoengsao](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-3K4H7C) · ฿8,300,000 ($230,556) · 7.5 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 34% of the area's price per m²
- [เมืองกาญจนบุรี, Kanchanaburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-G35X3F) · ฿725,000 ($20,139) · 2.87 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 60% of the area's price per m²
- [สวนผึ้ง, Ratchaburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-H61MBY) · ฿750,000 ($20,833) · 2.61 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 23% of the area's price per m²
- [อาจสามารถ, Roi Et](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-3NKDKR) · ฿1,225,000 ($34,028) · 3.06 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 48% of the area's price per m²
- [จอมทอง, Chiang Mai](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-ZRFYAS) · ฿610,000 ($16,944) · 1.3 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 15% of the area's price per m²
- [จะนะ, Songkhla](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-JS4QE4) · ฿935,000 ($25,972) · 2.23 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 13% of the area's price per m²
- [ปราณบุรี, Prachuap Khiri Khan](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-HT4RC1) · ฿210,000 ($5,833) · 0.75 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 8% of the area's price per m²
- [องครักษ์, Nakhon Nayok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-HGNJTP) · ฿300,000 ($8,333) · 0.75 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 48% of the area's price per m²
- [จอมทอง, Chiang Mai](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-QJV32D) · ฿445,000 ($12,361) · 0.91 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 16% of the area's price per m²
- [จอมทอง, Chiang Mai](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-VBYQ9K) · ฿460,000 ($12,778) · 0.95 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 16% of the area's price per m²
- [ปราณบุรี, Prachuap Khiri Khan](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-GRSKFA) · ฿640,000 ($17,778) · 0.8 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 23% of the area's price per m²
- [ปราณบุรี, Prachuap Khiri Khan](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-7YQJBJ) · ฿900,000 ($25,000) · 1.12 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 23% of the area's price per m²
- [บางบ่อ, Samut Prakan](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-HZJBGV) · ฿2,200,000 ($61,111) · 0.89 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 32% of the area's price per m²
- [องครักษ์, Nakhon Nayok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-HESXB6) · ฿150,000 ($4,167) · 0.5 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 36% of the area's price per m²
- [องครักษ์, Nakhon Nayok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-S2V3GJ) · ฿175,000 ($4,861) · 0.41 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 51% of the area's price per m²
- [ปักธงชัย, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-J64P6X) · ฿195,000 ($5,417) · 0.54 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 43% of the area's price per m²
- [เมืองประจวบคีรีขันธ์, Prachuap Khiri Khan](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-J3XDM9) · ฿200,000 ($5,556) · 0.5 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 11% of the area's price per m²
- [ไม้แก่น, Pattani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-PHPD0R) · ฿215,000 ($5,972) · 0.54 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 48% of the area's price per m²
- [ไม้แก่น, Pattani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MA5K4C) · ฿215,000 ($5,972) · 0.53 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 48% of the area's price per m²
- [หนองกี่, Buri Ram](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-P8P8GW) · ฿285,000 ($7,917) · 0.47 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 57% of the area's price per m²
- [โชคชัย, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-PNP15S) · ฿300,000 ($8,333) · 0.57 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 62% of the area's price per m²
- [ดอยหล่อ, Chiang Mai](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-EJA0VJ) · ฿395,000 ($10,972) · 0.38 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 34% of the area's price per m²
- [บางสะพาน, Prachuap Khiri Khan](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-QWH4VX) · ฿90,000 ($2,500) · 0.15 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 17% of the area's price per m²
- [บางสะพาน, Prachuap Khiri Khan](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-NQD1T0) · ฿115,000 ($3,194) · 0.25 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 13% of the area's price per m²
- [ปราณบุรี, Prachuap Khiri Khan](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-0FRR4F) · ฿180,000 ($5,000) · 0.25 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 21% of the area's price per m²
- [สายไหม, Bangkok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-6SQAPV) · ฿59,160,000 ($1,643,333) · 6.83 rai · pressure 20 · **pressure 0 -> 20** · bank NPA (forced sale)
- [ห้วยกระเจา, Kanchanaburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-1QAEX6) · ฿1,070,000 ($29,722) · 2.55 rai · pressure 20 · **pressure 0 -> 20** · bank NPA (forced sale)
- [ห้วยกระเจา, Kanchanaburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-EKNZ78) · ฿1,140,000 ($31,667) · 2.7 rai · pressure 20 · **pressure 0 -> 20** · bank NPA (forced sale)
- [ลานกระบือ, Kamphaeng Phet](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SP8S9R) · ฿1,535,000 ($42,639) · 2.55 rai · pressure 20 · **pressure 0 -> 20** · bank NPA (forced sale)
- [สว่างวีระวงศ์, Ubon Ratchathani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-3PCQFD) · ฿1,610,000 ($44,722) · 3.51 rai · pressure 20 · **pressure 0 -> 20** · bank NPA (forced sale)
- [เมืองสระแก้ว, Sa Kaeo](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-3P6G75) · ฿2,695,000 ($74,861) · 2.69 rai · pressure 20 · **pressure 0 -> 20** · bank NPA (forced sale)
- [พัฒนานิคม, Lopburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-AB7HWZ) · ฿700,000 ($19,444) · 2.5 rai · pressure 20 · **pressure 0 -> 20** · bank NPA (forced sale)
- [เมืองลำปาง, Lampang](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-DHH2VM) · ฿945,000 ($26,250) · 1.47 rai · pressure 20 · **pressure 0 -> 20** · bank NPA (forced sale)
- [เมืองลำพูน, Lamphun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-05N5F2) · ฿1,020,000 ($28,333) · 1.27 rai · pressure 20 · **pressure 0 -> 20** · bank NPA (forced sale)

## New today

Nothing today.

## Candidates to check by hand

- [ท่าวุ้ง, Lopburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SQC01T) · ฿1,332,000 ($37,000) · 2.67 rai · pressure 63 · price cut 20%; bank NPA (forced sale); 1710 days on the market
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-TWMWQ8) · ฿251,000 ($6,972) · 1.99 rai · pressure 46 · bank NPA (forced sale); 1710 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SZD8P0) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1710 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2B0D4K) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1710 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-20HE6Y) · ฿251,000 ($6,972) · 1.99 rai · pressure 46 · bank NPA (forced sale); 1710 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2KW94M) · ฿253,000 ($7,028) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1710 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-QKHHAD) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1710 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MRDVWE) · ฿248,000 ($6,889) · 1.96 rai · pressure 46 · bank NPA (forced sale); 1710 days on the market; listed by 2 agencies
- [ห้วยกระเจา, Kanchanaburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-DRRDS3) · ฿1,014,000 ($28,167) · 2.41 rai · pressure 46 · bank NPA (forced sale); 1710 days on the market; listed by 2 agencies
- [องครักษ์, Nakhon Nayok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-H2VG2C) · ฿840,000 ($23,333) · 1.0 rai · pressure 46 · bank NPA (forced sale); 1273 days on the market; listed by 2 agencies
- [คลองหลวง, Pathum Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-A20ZAF) · ฿6,253,000 ($173,694) · 0.99 rai · pressure 46 · bank NPA (forced sale); 1710 days on the market; listed by 2 agencies
- [โชคชัย, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MA7JRP) · ฿183,000 ($5,083) · 0.26 rai · pressure 46 · bank NPA (forced sale); 1710 days on the market; listed by 2 agencies
- [องครักษ์, Nakhon Nayok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SFF03P) · ฿158,000 ($4,389) · 0.25 rai · pressure 46 · bank NPA (forced sale); 1316 days on the market; listed by 2 agencies
- [โชคชัย, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-AXVM4X) · ฿208,000 ($5,778) · 0.25 rai · pressure 46 · bank NPA (forced sale); 1710 days on the market; listed by 2 agencies
- [หนองหาน, Udon Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2HX30A) · ฿49,000,000 ($1,361,111) · 189.34 rai · pressure 44 · bank NPA (forced sale); 1097 days on the market; 34% of the area's price per m²
