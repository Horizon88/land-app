# Thai distressed run · 2026-12-18

10535 Thai land and house listings tracked.

## Sources

| Step | Status | Rows | Note |
|---|---|---|---|
| propertyhub | ✅ ok | 2201 scraped / 2166 held | by province: [('Chiang Mai', 526), ('Prachuap Khiri Khan', 493), ('Surat Thani', 280), ('Nakhon Ratchasima', 275), ('Chiang Rai', 274), ('Phuket', 123), ('Krabi', 85), ('Trang', 37), ('Phang Nga', 32), ('Chumphon', 25),  |
| fazwaz-south | ✅ ok | 743 scraped / 600 held | by province: [('Songkhla', 81), ('Nakhon Si Thammarat', 80), ('Phang Nga', 79), ('Phuket', 62), ('Koh Samui', 59), ('Krabi', 55), ('Chumphon', 44), ('Koh Phangan', 35), ('Koh Lanta', 28), ('Koh Yao', 27), ('Trang', 19),  |
| dotproperty | ✅ ok | 5330 scraped / 2651 held | merged: 2664 new DotProperty rows (1142 dropped as FazWaz dupes); total 89800 / by province: [('Phuket', 786), ('Prachuap-khiri-khan', 708), ('Surat-thani', 468), ('Phangnga', 412), ('Krabi', 223), ('Nakhon-si-thammarat' |
| bam | ⛔ incomplete · 4d FAILING | 0 scraped / 3231 held | FAILING FOR 4 CONSECUTIVE DAYS. not merged, kept the old rows: land: HTTP Error 403: Forbidden; commercial: HTTP Error 403: Forbidden; condominium: HTTP Error 403: Forbidden |
| thailand-property | ⏸ off |  | its scraper reads at most 500 listings a run, so it can't give a complete snapshot to replace the old rows (follow-up) |
| clean | ✅ ok |  | countries now: [('USA', 21239), ('Japan', 20812), ('Thailand', 16014), ('Canada', 5097), ('Cyprus', 4995), ('Costa Rica', 4293), ('Austria', 3234), ('Portugal', 2244), ('Malaysia', 2145), ('Chile', 1854), ('Poland', 1349 |
| history | ✅ ok |  | history 2026-12-19: 103886 URLs tracked, +266 new, 36 price changes / enriched 89793 listings; distress changed on 2124 |
| companies | ✅ ok |  | th_company_lookup: nothing to look up |
| pressure | ✅ ok |  | 44 TH-J1Z2BC chiang rai $268,528: bank NPA (forced sale); 1707 days on the market; 2% of the area's price per m² / 44 TH-KCNKJP nakhon si thammarat $508,278: bank NPA (forced sale); 1707 days on the market; 5% of the are |

## Alerts: they just blinked

- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-375FPA) · ฿2,500,000 ($69,444) · 0.25 rai · pressure 21 · **pressure 6 -> 21** · company-held (offers company ownership / share transfer); 295 days on the market
- [วัดสิงห์, Chai Nat](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-5GM1TG) · ฿80,000 ($2,222) · 0.52 rai · pressure 20 · **pressure 0 -> 20** · bank NPA (forced sale)
- [เกาะจันทร์, Chonburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-12RRRX) · ฿21,000,000 ($583,333) · 5.0 rai · pressure 18 · **pressure 0 -> 18** · urgent-sale wording; 70% of the area's price per m²

## New today

- [หัวหิน ประจวบคีรีขันธ์, Prachuap Khiri Khan](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-BJWEK4) · ฿44,000,000 ($1,222,222) · 27.5 rai · pressure 24 · 840 days on the market; 46% of the area's price per m²
- [เกาะสมุย สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-Y7G375) · ฿80,000,000 ($2,222,222) · 41.57 rai · pressure 24 · 840 days on the market; 28% of the area's price per m²
- [เมืองภูเก็ต ภูเก็ต, Phuket](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-6JA6S3) · ฿112,000,000 ($3,111,111) · 16.0 rai · pressure 24 · 840 days on the market; 45% of the area's price per m²
- [ถลาง ภูเก็ต, Phuket](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-V8V9Y4) · ฿25,000,000 ($694,444) · 3.11 rai · pressure 24 · 840 days on the market; 51% of the area's price per m²

## Candidates to check by hand

- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-TWMWQ8) · ฿251,000 ($6,972) · 1.99 rai · pressure 46 · bank NPA (forced sale); 1707 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SZD8P0) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1707 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2B0D4K) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1707 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-20HE6Y) · ฿251,000 ($6,972) · 1.99 rai · pressure 46 · bank NPA (forced sale); 1707 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2KW94M) · ฿253,000 ($7,028) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1707 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-QKHHAD) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1707 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MRDVWE) · ฿248,000 ($6,889) · 1.96 rai · pressure 46 · bank NPA (forced sale); 1707 days on the market; listed by 2 agencies
- [คลองหลวง, Pathum Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-A20ZAF) · ฿6,253,000 ($173,694) · 0.99 rai · pressure 46 · bank NPA (forced sale); 1707 days on the market; listed by 2 agencies
- [หนองหาน, Udon Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2HX30A) · ฿49,000,000 ($1,361,111) · 189.34 rai · pressure 44 · bank NPA (forced sale); 1094 days on the market; 33% of the area's price per m²
- [แม่จัน, Chiang Rai](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-J1Z2BC) · ฿9,667,000 ($268,528) · 232.12 rai · pressure 44 · bank NPA (forced sale); 1707 days on the market; 2% of the area's price per m²
- [หัวไทร, Nakhon Si Thammarat](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-KCNKJP) · ฿18,298,000 ($508,278) · 217.83 rai · pressure 44 · bank NPA (forced sale); 1707 days on the market; 5% of the area's price per m²
- [วัฒนานคร, Sa Kaeo](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-J7PNT9) · ฿11,583,000 ($321,750) · 153.2 rai · pressure 44 · bank NPA (forced sale); 1707 days on the market; 11% of the area's price per m²
- [เขาย้อย, Phetchaburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-7792KY) · ฿32,078,000 ($891,056) · 152.75 rai · pressure 44 · bank NPA (forced sale); 1707 days on the market; 20% of the area's price per m²
- [เมืองอุดรธานี, Udon Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-G71PJ9) · ฿14,856,000 ($412,667) · 70.74 rai · pressure 44 · bank NPA (forced sale); 1635 days on the market; 27% of the area's price per m²
- [เมืองประจวบคีรีขันธ์, Prachuap Khiri Khan](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-YJ1BMD) · ฿26,600,000 ($738,889) · 92.01 rai · pressure 44 · bank NPA (forced sale); 1450 days on the market; 8% of the area's price per m²
