# Thai distressed run · 2026-12-19

10601 Thai land and house listings tracked.

## Sources

| Step | Status | Rows | Note |
|---|---|---|---|
| propertyhub | ✅ ok | 2196 scraped / 2171 held | by province: [('Chiang Mai', 523), ('Prachuap Khiri Khan', 493), ('Surat Thani', 280), ('Nakhon Ratchasima', 276), ('Chiang Rai', 275), ('Phuket', 123), ('Krabi', 86), ('Trang', 37), ('Phang Nga', 32), ('Chumphon', 21),  |
| fazwaz-south | ✅ ok | 743 scraped / 598 held | by province: [('Songkhla', 81), ('Nakhon Si Thammarat', 80), ('Phang Nga', 79), ('Koh Samui', 59), ('Phuket', 58), ('Krabi', 55), ('Chumphon', 44), ('Koh Phangan', 35), ('Koh Lanta', 28), ('Koh Yao', 27), ('Trang', 19),  |
| dotproperty | ✅ ok | 5325 scraped / 2660 held | merged: 2657 new DotProperty rows (1143 dropped as FazWaz dupes); total 115872 / by province: [('Phuket', 784), ('Prachuap-khiri-khan', 706), ('Surat-thani', 468), ('Phangnga', 411), ('Krabi', 221), ('Nakhon-si-thammarat |
| bam | ⛔ incomplete · 5d FAILING | 0 scraped / 3231 held | FAILING FOR 5 CONSECUTIVE DAYS. not merged, kept the old rows: land: HTTP Error 403: Forbidden; commercial: HTTP Error 403: Forbidden; condominium: HTTP Error 403: Forbidden |
| thailand-property | ⏸ off |  | its scraper reads at most 500 listings a run, so it can't give a complete snapshot to replace the old rows (follow-up) |
| clean | ✅ ok |  | countries now: [('Japan', 21285), ('USA', 21253), ('Thailand', 16083), ('Philippines', 6504), ('UAE', 6087), ('Canada', 5097), ('Cyprus', 4990), ('Costa Rica', 4395), ('Croatia', 3632), ('Austria', 3234), ('Paraguay', 24 |
| history | ✅ ok |  | history 2026-12-20: 130801 URLs tracked, +26012 new, 20 price changes / enriched 115865 listings; distress changed on 2111 |
| companies | ✅ ok |  | th_company_lookup: nothing to look up |
| pressure | ✅ ok |  | 44 TH-J1Z2BC chiang rai $268,528: bank NPA (forced sale); 1708 days on the market; 2% of the area's price per m² / 44 TH-KCNKJP nakhon si thammarat $508,278: bank NPA (forced sale); 1708 days on the market; 5% of the are |

## Alerts: they just blinked

- [เมืองขอนแก่น, Khon Kaen](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-AD5YFC) · ฿450,000 ($12,500) · 0.25 rai · pressure 12 · **pressure 0 -> 12** · urgent-sale wording
- [สามโคก, Pathum Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-M0BPYT) · ฿555,000 ($15,417) · 0.2 rai · pressure 12 · **pressure 0 -> 12** · urgent-sale wording

## New today

Nothing today.

## Candidates to check by hand

- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-TWMWQ8) · ฿251,000 ($6,972) · 1.99 rai · pressure 46 · bank NPA (forced sale); 1708 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SZD8P0) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1708 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2B0D4K) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1708 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-20HE6Y) · ฿251,000 ($6,972) · 1.99 rai · pressure 46 · bank NPA (forced sale); 1708 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2KW94M) · ฿253,000 ($7,028) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1708 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-QKHHAD) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1708 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MRDVWE) · ฿248,000 ($6,889) · 1.96 rai · pressure 46 · bank NPA (forced sale); 1708 days on the market; listed by 2 agencies
- [คลองหลวง, Pathum Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-A20ZAF) · ฿6,253,000 ($173,694) · 0.99 rai · pressure 46 · bank NPA (forced sale); 1708 days on the market; listed by 2 agencies
- [หนองหาน, Udon Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2HX30A) · ฿49,000,000 ($1,361,111) · 189.34 rai · pressure 44 · bank NPA (forced sale); 1095 days on the market; 33% of the area's price per m²
- [แม่จัน, Chiang Rai](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-J1Z2BC) · ฿9,667,000 ($268,528) · 232.12 rai · pressure 44 · bank NPA (forced sale); 1708 days on the market; 2% of the area's price per m²
- [หัวไทร, Nakhon Si Thammarat](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-KCNKJP) · ฿18,298,000 ($508,278) · 217.83 rai · pressure 44 · bank NPA (forced sale); 1708 days on the market; 5% of the area's price per m²
- [วัฒนานคร, Sa Kaeo](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-J7PNT9) · ฿11,583,000 ($321,750) · 153.2 rai · pressure 44 · bank NPA (forced sale); 1708 days on the market; 11% of the area's price per m²
- [เขาย้อย, Phetchaburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-7792KY) · ฿32,078,000 ($891,056) · 152.75 rai · pressure 44 · bank NPA (forced sale); 1708 days on the market; 22% of the area's price per m²
- [เมืองอุดรธานี, Udon Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-G71PJ9) · ฿14,856,000 ($412,667) · 70.74 rai · pressure 44 · bank NPA (forced sale); 1636 days on the market; 27% of the area's price per m²
- [เมืองประจวบคีรีขันธ์, Prachuap Khiri Khan](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-YJ1BMD) · ฿26,600,000 ($738,889) · 92.01 rai · pressure 44 · bank NPA (forced sale); 1451 days on the market; 8% of the area's price per m²
